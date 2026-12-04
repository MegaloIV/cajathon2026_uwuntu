"""Modelo jerárquico bayesiano de la temporada y la volatilidad del ingreso por sector.

Se ajusta **fuera de línea** (Bloque 3 de Matías): aquí se muestrea con PyMC y se guardan
los parámetros en data/processed/. La API y `cash_flow.py`/`simulation.py` solo los leen;
nunca se muestrea durante una petición. PyMC va en el grupo `bayes` y solo se importa dentro
de este script (no se instala en CI ni en la imagen de la API).

Datos: las series mensuales del BCRP que deja `scripts/bcrp_sectors.py` en
`bcrp_series.parquet`. Cada observación es el cociente de un mes contra el promedio móvil
centrado de 12 meses (`bcrp_sectors.seasonal_ratios`: mismos años excluidos y mismo método
que `sector_seasonality`).

Modelo (docs/backend/fuentes-datos-etl.md §2.12). Para el sector s, el mes calendario m y
el año y, con el log del cociente centrado en cero por sector:

    log(cociente) = efecto_mes[s, m] + efecto_año[s, y] + ruido
    efecto_mes[s, :] ~ Normal(μ, τ) con suma cero por sector
    efecto_año[s, y] ~ Normal(0, σ_año[s])
    ruido ~ Normal(0, σ_mes[s])

Los efectos mensuales de cada sector se encogen hacia el efecto común μ (partial pooling);
τ dice cuánto se aleja un sector del patrón común. La variación entre años y el ruido
mensual se estiman por sector.

Límite: el nivel es el sector del BCRP, no la zona. La zona ya entra al motor por otra vía
(`season.client_seasonality` mezcla la temporada de la actividad principal de la zona) y no
hay datos de ingreso por zona para estimar un nivel zonal.

Salidas en data/processed/:
- sector_seasonality_bayes.parquet: sector, month, factor, factor_sd. `factor` es el
  exponencial del efecto mensual posterior medio, normalizado a promedio 1.
- sector_income_volatility.parquet: sector, sigma_month, sigma_year. Medias posteriores en
  la escala del desvío del log que usa `domain/simulation.py` (lognormal de media 1).

Uso (desde backend/, con el grupo bayes; tarda unos minutos):
    uv run --group bayes python -m scripts.bayes_seasonality
"""

import argparse
import importlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.bcrp_sectors import DATA_DIR, MIN_YEARS, SECTORS, seasonal_ratios

logger = logging.getLogger("bayes_seasonality")

SEED = 2026
# Priors débiles, en la escala del log del cociente (0.1 ≈ 10 %).
PRIOR_MU = 0.3  # patrón común: meses de hasta ±30 % del promedio
PRIOR_TAU = 0.15  # cuánto se aleja un sector del patrón común (HalfNormal)
PRIOR_SIGMA_YEAR = 0.15  # variación entre años de un sector (HalfNormal)
PRIOR_SIGMA_MONTH = 0.3  # ruido mensual de un sector (HalfNormal)
MAX_SIGMA = 0.99  # tope de seguridad: datasets/context.py exige σ < 1
# Un mes que se aleja de la mediana de su mes calendario más de OUTLIER_SCALES veces el
# desvío robusto del sector (MAD × 1.4826) no es temporada ni ruido del negocio: es un paro,
# un cambio de base o un error de la serie. Sin este filtro, tres meses de la serie de
# calzado (caídas de 70 % a 75 % en un solo mes) inflaban su σ mensual de 0.20 a 0.32.
OUTLIER_SCALES = 5.0


@dataclass(frozen=True)
class Observations:
    """Datos del modelo: una fila por mes observado."""

    sectors: tuple[str, ...]
    sector: np.ndarray  # (N,) índice del sector
    month: np.ndarray  # (N,) 0 = enero
    year_group: np.ndarray  # (N,) índice del par (sector, año)
    year_group_sector: np.ndarray  # (Y,) sector de cada par (sector, año)
    log_ratio: np.ndarray  # (N,) log del cociente, centrado en cero por sector


def typical_months(log_ratio: np.ndarray, month: np.ndarray) -> np.ndarray:
    """Máscara de los meses que no son atípicos dentro de un sector.

    Se compara cada mes con la mediana de su mes calendario y se descarta el que se aleja
    más de `OUTLIER_SCALES` desvíos robustos (MAD × 1.4826, que no se deja arrastrar por
    los mismos atípicos). Si el desvío robusto es cero, se conservan todos.
    """
    deviation = log_ratio.astype(float).copy()
    for m in np.unique(month):
        deviation[month == m] -= np.median(log_ratio[month == m])
    scale = 1.4826 * float(np.median(np.abs(deviation - np.median(deviation))))
    if scale <= 0:
        return np.ones(len(log_ratio), dtype=bool)
    return np.abs(deviation) <= OUTLIER_SCALES * scale


def build_observations(series: pd.DataFrame) -> Observations:
    """Series largas (sector, period, value) → observaciones del modelo.

    Los meses atípicos se descartan (`typical_months`). Un sector con menos de `MIN_YEARS`
    años por mes se deja fuera. El log del cociente se
    centra por sector: el promedio de los cocientes es 1, pero el de sus logs queda un poco
    por debajo de 0 y, sin centrarlo, ese desvío lo absorberían los efectos de año.
    """
    sectors: list[str] = []
    parts: list[pd.DataFrame] = []
    for sec in (s.sector for s in SECTORS):
        sub = series[series["sector"] == sec]
        if sub.empty:
            continue
        ratios = seasonal_ratios(
            pd.Series(np.asarray(sub["value"], dtype=float), index=pd.DatetimeIndex(sub["period"]))
        )
        ratio = np.asarray(ratios["ratio"], dtype=float)
        month = np.asarray(ratios["month"], dtype=int)[ratio > 0]
        year = np.asarray(ratios["year"], dtype=int)[ratio > 0]
        log_ratio = np.log(ratio[ratio > 0])
        keep = typical_months(log_ratio, month)
        if not keep.all():
            logger.info("Sector %s: %d meses atípicos fuera del modelo", sec, int((~keep).sum()))
        month, year, log_ratio = month[keep], year[keep], log_ratio[keep]
        years_per_month = np.bincount(month, minlength=13)[1:]
        if len(log_ratio) == 0 or years_per_month.min() < MIN_YEARS:
            logger.warning("Sector %s sin años normales suficientes: no entra al modelo", sec)
            continue
        parts.append(
            pd.DataFrame(
                {
                    "sector": len(sectors),
                    "month": month - 1,
                    "year": year,
                    "log_ratio": log_ratio - log_ratio.mean(),
                }
            )
        )
        sectors.append(sec)
    if not parts:
        raise SystemExit("Ningún sector tiene años normales suficientes para el modelo")
    data = pd.concat(parts, ignore_index=True)
    pairs = data[["sector", "year"]].drop_duplicates().reset_index(drop=True)
    pair_index = {(int(s), int(y)): i for i, (s, y) in enumerate(pairs.itertuples(index=False))}
    return Observations(
        sectors=tuple(sectors),
        sector=data["sector"].to_numpy(dtype=int),
        month=data["month"].to_numpy(dtype=int),
        year_group=np.array(
            [
                pair_index[(int(s), int(y))]
                for s, y in zip(data["sector"], data["year"], strict=True)
            ]
        ),
        year_group_sector=np.asarray(pairs["sector"], dtype=int),
        log_ratio=data["log_ratio"].to_numpy(dtype=float),
    )


def build_model(obs: Observations) -> Any:  # noqa: ANN401  (el modelo es de PyMC, que no se importa arriba)
    """Modelo de PyMC de la docstring del módulo (parametrización no centrada)."""
    pm = importlib.import_module("pymc")
    n_sectors = len(obs.sectors)
    with pm.Model() as model:
        # Patrón mensual común y desvío de cada sector respecto de él; ambos de suma cero,
        # así que cada efecto_mes[s, :] también suma cero.
        mu = pm.ZeroSumNormal("mu", sigma=PRIOR_MU, shape=12)
        tau = pm.HalfNormal("tau", sigma=PRIOR_TAU)
        z_month = pm.ZeroSumNormal("z_month", sigma=1.0, shape=(n_sectors, 12))
        month_effect = pm.Deterministic("month_effect", mu[None, :] + tau * z_month)

        sigma_year = pm.HalfNormal("sigma_year", sigma=PRIOR_SIGMA_YEAR, shape=n_sectors)
        z_year = pm.Normal("z_year", 0.0, 1.0, shape=len(obs.year_group_sector))
        year_effect = z_year * sigma_year[obs.year_group_sector]

        sigma_month = pm.HalfNormal("sigma_month", sigma=PRIOR_SIGMA_MONTH, shape=n_sectors)
        pm.Normal(
            "log_ratio",
            mu=month_effect[obs.sector, obs.month] + year_effect[obs.year_group],
            sigma=sigma_month[obs.sector],
            observed=obs.log_ratio,
        )
    return model


@dataclass(frozen=True)
class Posterior:
    """Las muestras posteriores que usan las tablas, con forma (cadenas, muestras, ...)."""

    month_effect: np.ndarray  # (C, D, S, 12)
    sigma_month: np.ndarray  # (C, D, S)
    sigma_year: np.ndarray  # (C, D, S)


def seasonal_table(sectors: tuple[str, ...], month_effect: np.ndarray) -> pd.DataFrame:
    """Efectos mensuales posteriores → sector, month, factor, factor_sd.

    `factor` es el exponencial del efecto medio, normalizado a promedio 1; `factor_sd` es la
    desviación posterior del mismo factor (normalizando cada muestra).
    """
    draws = month_effect.reshape(-1, *month_effect.shape[2:])  # (M, S, 12)
    mean_factor = np.exp(draws.mean(axis=0))  # (S, 12)
    factor = mean_factor / mean_factor.mean(axis=1, keepdims=True)
    per_draw = np.exp(draws)
    per_draw = per_draw / per_draw.mean(axis=2, keepdims=True)
    factor_sd = per_draw.std(axis=0, ddof=1)
    rows = [
        {
            "sector": sector,
            "month": m + 1,
            "factor": round(float(factor[s, m]), 4),
            "factor_sd": round(float(factor_sd[s, m]), 4),
        }
        for s, sector in enumerate(sectors)
        for m in range(12)
    ]
    return pd.DataFrame(rows)


def volatility_table(
    sectors: tuple[str, ...], sigma_month: np.ndarray, sigma_year: np.ndarray
) -> pd.DataFrame:
    """σ posteriores → sector, sigma_month, sigma_year para `simulation.py`.

    El modelo ya está en log, la misma escala que el `sigma` del lognormal de media 1 del
    motor: la conversión es la media posterior, acotada a (0, MAX_SIGMA].
    """
    month = np.clip(sigma_month.reshape(-1, sigma_month.shape[-1]).mean(axis=0), 1e-4, MAX_SIGMA)
    year = np.clip(sigma_year.reshape(-1, sigma_year.shape[-1]).mean(axis=0), 1e-4, MAX_SIGMA)
    return pd.DataFrame(
        {
            "sector": list(sectors),
            "sigma_month": np.round(month, 4),
            "sigma_year": np.round(year, 4),
        }
    )


def sample(
    obs: Observations, draws: int, tune: int, chains: int, seed: int = SEED
) -> tuple[Posterior, dict[str, float]]:
    """Muestrea con NUTS y devuelve la posterior y los diagnósticos (R-hat, ESS, divergencias)."""
    pm = importlib.import_module("pymc")
    az = importlib.import_module("arviz")
    with build_model(obs):
        idata = pm.sample(
            draws=draws,
            tune=tune,
            chains=chains,
            cores=chains,
            random_seed=seed,
            target_accept=0.95,
            progressbar=False,
        )
    names = ["mu", "tau", "z_month", "sigma_year", "z_year", "sigma_month"]
    summary = az.summary(idata, var_names=names)
    diagnostics = {
        "rhat_max": float(summary["r_hat"].max()),
        "ess_bulk_min": float(summary["ess_bulk"].min()),
        "ess_tail_min": float(summary["ess_tail"].min()),
        "divergences": float(idata.sample_stats["diverging"].sum()),
        "tau_mean": float(idata.posterior["tau"].mean()),
    }
    post = idata.posterior
    return (
        Posterior(
            month_effect=post["month_effect"].to_numpy(),
            sigma_month=post["sigma_month"].to_numpy(),
            sigma_year=post["sigma_year"].to_numpy(),
        ),
        diagnostics,
    )


def load_series(data_dir: Path) -> pd.DataFrame:
    """Las series de `bcrp_sectors.py` (columnas sector, period, value)."""
    path = data_dir / "processed" / "bcrp_series.parquet"
    if not path.is_file():
        raise SystemExit(f"Falta {path}: corre antes scripts/bcrp_sectors.py")
    return pd.DataFrame(pd.read_parquet(path)[["sector", "period", "value"]])


def main() -> None:
    parser = argparse.ArgumentParser(description="Temporada y volatilidad bayesianas por sector")
    parser.add_argument("--draws", type=int, default=2000, help="muestras por cadena")
    parser.add_argument("--tune", type=int, default=2000, help="pasos de calentamiento")
    parser.add_argument("--chains", type=int, default=4)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    obs = build_observations(load_series(DATA_DIR))
    logger.info(
        "%d sectores, %d observaciones, %d pares sector-año",
        len(obs.sectors),
        len(obs.log_ratio),
        len(obs.year_group_sector),
    )
    posterior, diagnostics = sample(obs, args.draws, args.tune, args.chains, args.seed)
    for key, value in diagnostics.items():
        logger.info("  %s = %.4f", key, value)

    out = DATA_DIR / "processed"
    seasonal = seasonal_table(obs.sectors, posterior.month_effect)
    volatility = volatility_table(obs.sectors, posterior.sigma_month, posterior.sigma_year)
    seasonal.to_parquet(out / "sector_seasonality_bayes.parquet", index=False)
    volatility.to_parquet(out / "sector_income_volatility.parquet", index=False)
    logger.info(
        "%d sectores → sector_seasonality_bayes y sector_income_volatility", len(volatility)
    )
    logger.info("\n%s", volatility.to_string(index=False))


if __name__ == "__main__":
    main()
