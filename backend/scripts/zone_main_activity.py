"""Actividad principal de cada zona: mezcla de giros del padrón SUNAT y su temporada.

Entrevista sobre el ciclo del negocio (docs/entrevista-ciclo-negocio.md, decisión 3): el
perfil del negocio depende de la zona, de la actividad principal de la zona y del rubro.
"En una zona agrícola, hasta la bodega sigue la cosecha".

Entrada:
- data/processed/sunat_companies.parquet: empresas activas por zona y giro
  (scripts/sunat_registry.py). Sin copia de respaldo: hay que correr antes el ETL.
- data/processed/business_types.parquet (o su copia en fallback/): giro → `bcrp_sector`.
- data/processed/sector_seasonality.parquet (o su copia en fallback/): 12 factores por sector.
- data/processed/zones.parquet (o su copia en fallback/): las zonas del catálogo.

Cálculo, por zona:
- Mezcla de giros: empresas de cada giro ÷ empresas con giro identificado. No entra
  `other_business` (nombres que no dicen el rubro, la mitad del padrón).
- Actividad principal: el giro con más empresas (empate: el id menor), su participación y su
  sector BCRP. También las 3 principales con su participación (`top3`, texto JSON).
- Concentración: HHI = Σ_g s_g², de 1/26 (los 26 giros identificados por igual) a 1 (un solo giro).
- Temporada de la zona: f_zona(m) = Σ_g s_g · f_sector(g)(m), normalizada a promedio 1, y su
  amplitud (máx − mín). Un giro cuyo sector no tiene serie aporta una temporada plana.
- Confiabilidad: `reliable` si la zona tiene al menos `MIN_IDENTIFIED_COMPANIES` empresas
  con giro identificado. Con 30 empresas, el error estándar de una participación de 0.3 es
  √(0.3 × 0.7 / 30) ≈ 0.08; con 5, ≈ 0.2, y una sola empresa cambia la actividad principal.
- Zonas del catálogo sin empresas identificadas: sin actividad principal, participación y
  HHI en 0, temporada plana y `reliable = false`.

Límites: el padrón solo cuenta personas jurídicas (RUC 20) y las ubica por su domicilio
fiscal, así que construcción (con los consorcios) y transporte encabezan casi todas las zonas
urbanas, y el agro de los valles aparece a veces en Trujillo.

Salidas en data/processed/ (con `source` y `downloaded_on`):
- zone_main_activity.parquet: `zone`, `main_business_type`, `main_share`, `main_sector`,
  `top3`, `hhi`, `seasonal_amplitude`, `identified_companies`, `total_companies`, `reliable`.
- zone_activity_seasonality.parquet: `zone`, `month` (1..12), `factor` (promedio 1).

Uso (desde backend/, después de sunat_registry.py y bcrp_sectors.py):
    uv run python scripts/zone_main_activity.py
"""

import json
import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger("zone_main_activity")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GENERIC_TYPE = "other_business"  # el mismo de scripts/sunat_registry.py: rubro no identificable
MIN_IDENTIFIED_COMPANIES = 30  # umbral de confiabilidad (ver el docstring del módulo)
TOP_N = 3
MONTHS = np.arange(1, 13)
SOURCE = (
    "SUNAT, padrón reducido RUC (mezcla de giros por zona, sin other_business); "
    "temporada: sector_seasonality (BCRP)"
)
COLUMNS = (
    "zone",
    "main_business_type",
    "main_share",
    "main_sector",
    "top3",
    "hhi",
    "seasonal_amplitude",
    "identified_companies",
    "total_companies",
    "reliable",
)

Counts = Mapping[str, float]  # giro → empresas activas


@dataclass(frozen=True)
class MixSummary:
    """Actividad principal, las 3 principales y la concentración de una mezcla de giros."""

    main_business_type: str | None
    main_share: float
    top3: str  # JSON: [{"business_type": ..., "share": ...}, ...]
    hhi: float
    identified_companies: int


def business_mix(companies: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Empresas activas por zona y giro identificado (sin `other_business` ni ceros)."""
    mix: dict[str, dict[str, float]] = defaultdict(dict)
    for zone, giro, n in zip(
        companies["zone"].astype(str),
        companies["business_type"].astype(str),
        companies["active_companies"].astype(float),
        strict=True,
    ):
        if giro != GENERIC_TYPE and n > 0:
            mix[zone][giro] = mix[zone].get(giro, 0.0) + float(n)
    return dict(mix)


def sector_factors(seasonality: pd.DataFrame) -> dict[str, np.ndarray]:
    """Los 12 factores de cada sector con serie completa, normalizados a promedio 1."""
    out: dict[str, np.ndarray] = {}
    for sector, rows in seasonality.groupby("sector"):
        factors = rows.sort_values("month")["factor"].to_numpy(dtype=float)
        if factors.size == 12 and np.all(factors > 0):
            out[str(sector)] = factors / factors.mean()
    return out


def type_factors(
    sector_of: Mapping[str, str], by_sector: Mapping[str, np.ndarray]
) -> dict[str, np.ndarray]:
    """Temporada de cada giro: la de su sector, o plana si el sector no tiene serie."""
    return {giro: by_sector.get(sector, np.ones(12)) for giro, sector in sector_of.items()}


def summarize(counts: Counts) -> MixSummary:
    """Actividad principal, las 3 principales y el HHI de una zona."""
    total = sum(n for n in counts.values() if n > 0)
    if total == 0:
        return MixSummary(None, 0.0, "[]", 0.0, 0)
    # empate: gana el id menor, para que el resultado no dependa del orden de las filas
    ranked = sorted(
        ((giro, n / total) for giro, n in counts.items() if n > 0), key=lambda x: (-x[1], x[0])
    )
    top = [{"business_type": g, "share": round(s, 6)} for g, s in ranked[:TOP_N]]
    return MixSummary(
        main_business_type=ranked[0][0],
        main_share=ranked[0][1],
        top3=json.dumps(top, ensure_ascii=False),
        hhi=float(sum(s * s for _, s in ranked)),
        identified_companies=round(total),
    )


def zone_seasonality(counts: Counts, factors: Mapping[str, np.ndarray]) -> np.ndarray:
    """Temporada de la zona ponderada por su mezcla de giros (promedio 1; plana sin datos)."""
    total = sum(n for n in counts.values() if n > 0)
    if total == 0:
        return np.ones(12)
    mixed = np.zeros(12)
    for giro, n in counts.items():
        if n > 0:
            mixed += (n / total) * factors.get(giro, np.ones(12))
    return mixed / mixed.mean()


def build_tables(
    companies: pd.DataFrame,
    sector_of: Mapping[str, str],
    seasonality: pd.DataFrame,
    zones: Sequence[str],
    min_companies: int = MIN_IDENTIFIED_COMPANIES,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Las dos salidas: resumen por zona y temporada por zona y mes."""
    mix = business_mix(companies)
    totals: dict[str, int] = defaultdict(int)
    for zone, n in zip(companies["zone"].astype(str), companies["active_companies"], strict=True):
        totals[zone] += int(n)
    unknown = sorted(set(companies["business_type"].astype(str)) - set(sector_of) - {GENERIC_TYPE})
    if unknown:
        logger.warning("  ! giros fuera del catálogo, con temporada plana: %s", ", ".join(unknown))
    factors = type_factors(sector_of, sector_factors(seasonality))
    extra = sorted(set(mix) - set(zones))
    if extra:
        logger.warning("  ! %d zonas con empresas y fuera del catálogo: se agregan", len(extra))

    summary: list[dict[str, object]] = []
    monthly: list[pd.DataFrame] = []
    for zone in [*zones, *extra]:
        counts = mix.get(zone, {})
        mixed = summarize(counts)
        curve = zone_seasonality(counts, factors)
        main = mixed.main_business_type
        summary.append(
            {
                "zone": zone,
                **asdict(mixed),
                "main_sector": sector_of.get(main) if main is not None else None,
                "seasonal_amplitude": float(curve.max() - curve.min()),
                "total_companies": totals.get(zone, 0),
                "reliable": mixed.identified_companies >= min_companies,
            }
        )
        monthly.append(pd.DataFrame({"zone": zone, "month": MONTHS, "factor": curve}))
    return pd.DataFrame(summary, columns=list(COLUMNS)), pd.concat(monthly, ignore_index=True)


def _read(data_dir: Path, name: str, *, fallback: bool = True) -> pd.DataFrame:
    """La tabla procesada o, si se permite, su copia de data/fallback/."""
    processed = data_dir / "processed" / f"{name}.parquet"
    if processed.is_file():
        return pd.read_parquet(processed)
    backup = data_dir / "fallback" / f"{name}.json"
    if fallback and backup.is_file():
        return pd.read_json(backup)
    raise SystemExit(f"Falta {processed}: corre antes su script de ETL")


def build(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee las entradas y arma las dos tablas, con `source` y `downloaded_on`."""
    companies = _read(data_dir, "sunat_companies", fallback=False)
    catalog = _read(data_dir, "business_types")
    sector_of = dict(
        zip(catalog["id"].astype(str), catalog["bcrp_sector"].astype(str), strict=True)
    )
    zones = [str(z) for z in _read(data_dir, "zones")["id"]]
    summary, monthly = build_tables(
        companies, sector_of, _read(data_dir, "sector_seasonality"), zones
    )
    downloaded = companies["downloaded_on"].max() if "downloaded_on" in companies else None
    for table in (summary, monthly):
        table["source"] = SOURCE
        table["downloaded_on"] = downloaded
    return summary, monthly


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    summary, monthly = build()
    processed = DATA_DIR / "processed"
    summary.to_parquet(processed / "zone_main_activity.parquet", index=False)
    monthly.to_parquet(processed / "zone_activity_seasonality.parquet", index=False)
    logger.info("Zona: actividad principal (participación) · HHI · amplitud · empresas")
    rows = sorted(summary.to_dict("records"), key=lambda r: -int(r["identified_companies"]))
    for r in rows:
        logger.info(
            "  %-26s %-22s %.2f · %.3f · %.3f · %5d%s",
            r["zone"],
            r["main_business_type"] if isinstance(r["main_business_type"], str) else "—",
            r["main_share"],
            r["hhi"],
            r["seasonal_amplitude"],
            r["identified_companies"],
            "" if r["reliable"] else "  (poco confiable)",
        )
    reliable = sum(bool(r["reliable"]) for r in rows)
    logger.info(
        "✓ zone_main_activity.parquet y zone_activity_seasonality.parquet: %d zonas, "
        "%d confiables (≥ %d empresas identificadas)",
        len(rows),
        reliable,
        MIN_IDENTIFIED_COMPANIES,
    )


if __name__ == "__main__":
    main()
