"""Genera la cartera sintética sobre el catálogo real (padrón SUNAT y temporada BCRP).

Mientras no lleguen los datos de la Caja, la cartera del backtest y de la planificación
se arma así, con semilla fija:
- **Zona:** según las empresas activas de cada distrito (`zones.parquet`).
- **Giro:** según la mezcla de giros *de esa zona* (`sunat_companies.parquet`), así El
  Porvenir tiene más calzado que el Cercado. `other_business` (el nombre no dice el rubro)
  no entra en la mezcla: se supone que esas empresas se reparten como las identificadas.
  Una zona sin ningún giro identificado usa la mezcla de toda la región.
- **Sin RUC:** una parte de los clientes no tiene RUC (`has_ruc = false`), según la
  informalidad de las mypes de la ENAHO (ver NO_RUC_SHARE).
- **Monto, plazo, tasa y perfil:** como `demo_portfolio` (datasets/demo.py): la cuota es
  del 20 % al 38 % del saldo neto; los meses fuertes y flojos son los 3 más altos y los 3
  más bajos de la temporada del giro (`load_data(...).context.seasonality`).
- **Vigente al mes de referencia:** cada crédito empezó en uno de los `term_months` meses
  que terminan en AS_OF, así todos tienen saldo en la planificación.

Salidas: data/processed/portfolio.parquet y la copia versionada data/fallback/portfolio.json.
Las carga en Supabase scripts/load_portfolio.py. Sin nombres, DNI ni RUC.

Uso (desde backend/):
    uv run python -m scripts.synthetic_portfolio            # 600 créditos, semilla 2026
    uv run python -m scripts.synthetic_portfolio --n 1000 --seed 7
"""

import argparse
import json
import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.datasets.context import load_data
from app.datasets.portfolio import JSON_NAME, PARQUET_NAME, to_record
from app.db.portfolio import PortfolioLoanRow
from app.domain.contract import ClientProfile, LoanRequest

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PROCESSED = DATA_DIR / "processed"
FALLBACK = DATA_DIR / "fallback"

SEED = 2026
# Medido el 03/12/2026 (8 núcleos, mediana de 3): con 600 créditos, POST
# /portfolio/simulation tarda 2.4 s y GET /planning/zones 0.02 s; con 1000, 4.1 s y 0.02 s
# (docs/backend/fuentes-datos-etl.md, 2.10).
N_LOANS = 600
AS_OF = date(2026, 12, 1)  # mes de referencia: la cartera está vigente en este mes

# ComexPerú, "Las micro y pequeñas empresas en el Perú. Resultados en 2024" (julio de
# 2025), con la ENAHO 2024 del INEI: el 86.8 % de las mypes no tiene RUC. No publica la
# cifra de La Libertad (está entre el 83 % de los departamentos menos informales y el
# 91 % de los más informales); se usa la nacional.
NO_RUC_SHARE = 0.868
NO_RUC_SOURCE = (
    "ComexPerú, Las mypes en el Perú. Resultados en 2024 (ENAHO 2024, INEI): 86.8 % sin RUC"
)
UNIDENTIFIED = "other_business"  # giro de las empresas cuyo nombre no dice el rubro

# Para ids estables: la misma semilla y posición dan el mismo uuid (carga idempotente).
_NAMESPACE = uuid.UUID("6f1c9a57-2b0e-4c55-9d1b-1f3f3c2a2026")


@dataclass(frozen=True)
class BusinessMix:
    """Giros posibles de una zona y su probabilidad."""

    business_types: list[str]
    probabilities: np.ndarray


def zone_weights(zones: pd.DataFrame) -> dict[str, float]:
    """Peso de cada zona: sus empresas activas en el padrón SUNAT."""
    return {
        str(z): max(float(c), 0.0)
        for z, c in zip(zones["id"], zones["active_companies"], strict=True)
    }


def _mix(counts: Mapping[str, float]) -> BusinessMix | None:
    total = sum(counts.values())
    if total <= 0:
        return None
    ids = sorted(counts)
    return BusinessMix(ids, np.array([counts[i] / total for i in ids]))


def business_mix(
    companies: pd.DataFrame, business_types: Sequence[str]
) -> tuple[dict[str, BusinessMix], BusinessMix]:
    """Mezcla de giros identificados por zona, y la de toda la región como respaldo."""
    known = set(business_types) - {UNIDENTIFIED}
    counts: dict[str, dict[str, float]] = defaultdict(dict)
    regional: dict[str, float] = defaultdict(float)
    for zone, business, active in zip(
        companies["zone"], companies["business_type"], companies["active_companies"], strict=True
    ):
        if str(business) in known and float(active) > 0:
            counts[str(zone)][str(business)] = float(active)
            regional[str(business)] += float(active)
    by_zone = {zone: mix for zone, c in counts.items() if (mix := _mix(c)) is not None}
    fallback = _mix(regional)
    if fallback is None:  # sin ningún giro identificado: todos por igual
        fallback = _mix(dict.fromkeys(sorted(business_types), 1.0))
    if fallback is None:
        raise ValueError("No hay giros en el catálogo")
    return by_zone, fallback


def annuity(amount: float, annual_rate: float, term_months: int) -> float:
    """Cuota fija del método francés (para dimensionar el ingreso del cliente)."""
    r = (1 + annual_rate) ** (1 / 12) - 1
    return amount * r / (1 - (1 + r) ** -term_months)


def _season_months(factors: np.ndarray) -> tuple[list[int], list[int]]:
    """Los 3 meses más fuertes y los 3 más flojos; ninguno si la temporada es plana."""
    if np.ptp(factors) < 1e-9:
        return [], []
    order = np.argsort(factors, kind="stable")
    return sorted(int(i) + 1 for i in order[-3:]), sorted(int(i) + 1 for i in order[:3])


def _months_before(month: date, k: int) -> date:
    index = month.year * 12 + month.month - 1 - k
    return date(index // 12, index % 12 + 1, 1)


def _loan(
    rng: np.random.Generator,
    business: str,
    zone: str,
    seasonality: Mapping[str, np.ndarray],
    as_of: date,
) -> LoanRequest:
    """Un crédito con la lógica de `demo_portfolio` (cuota del 20 % al 38 % del saldo neto)."""
    strong, weak = _season_months(np.asarray(seasonality[business], dtype=float))
    amount = float(np.clip(round(rng.lognormal(np.log(12_000), 0.5) / 500) * 500, 3_000, 40_000))
    term = int(rng.choice([6, 9, 12, 18, 24], p=[0.1, 0.15, 0.4, 0.2, 0.15]))
    rate = round(float(rng.uniform(0.28, 0.42)), 2)
    fixed_expenses = round(float(rng.uniform(1_500, 3_500)), -1)
    other_debt = round(float(rng.uniform(150, 600)), -1) if rng.random() < 0.3 else 0.0
    household = round(float(rng.uniform(300, 1_200)), -1) if rng.random() < 0.3 else 0.0
    net_surplus = annuity(amount, rate, term) / rng.uniform(0.20, 0.38)
    income = max(fixed_expenses + other_debt + net_surplus - household, fixed_expenses + 500)
    return LoanRequest(
        business_type=business,
        zone=zone,
        amount=amount,
        term_months=term,
        annual_rate=rate,
        start_month=_months_before(as_of, int(rng.integers(0, term))),
        profile=ClientProfile(
            strong_months=strong,
            weak_months=weak,
            no_income_months=[],
            typical_monthly_income=round(float(income), -1),
            fixed_expenses=fixed_expenses,
            other_household_income=household,
            other_debt_payments=other_debt,
        ),
    )


def generate(
    zones: pd.DataFrame,
    companies: pd.DataFrame,
    seasonality: Mapping[str, np.ndarray],
    n: int = N_LOANS,
    seed: int = SEED,
    no_ruc_share: float = NO_RUC_SHARE,
    as_of: date = AS_OF,
) -> list[PortfolioLoanRow]:
    """Cartera sintética reproducible: zona por empresas activas y giro por la mezcla local."""
    if n <= 0:
        raise ValueError("La cartera necesita al menos un crédito")
    if not 0 <= no_ruc_share <= 1:
        raise ValueError(f"Proporción sin RUC fuera de 0..1: {no_ruc_share}")
    weights = {z: w for z, w in zone_weights(zones).items() if w > 0}
    if not weights:
        raise ValueError("Ninguna zona tiene empresas activas")
    zone_ids = sorted(weights)
    zone_probs = np.array([weights[z] for z in zone_ids]) / sum(weights.values())
    by_zone, regional = business_mix(companies, list(seasonality))

    rng = np.random.default_rng(seed)
    rows: list[PortfolioLoanRow] = []
    for i, zone_index in enumerate(rng.choice(len(zone_ids), size=n, p=zone_probs)):
        zone = zone_ids[int(zone_index)]
        mix = by_zone.get(zone, regional)
        business = mix.business_types[int(rng.choice(len(mix.business_types), p=mix.probabilities))]
        has_ruc = bool(rng.random() >= no_ruc_share)
        rows.append(
            PortfolioLoanRow(
                id=str(uuid.uuid5(_NAMESPACE, f"{seed}:{i}")),
                loan=_loan(rng, business, zone, seasonality, as_of),
                has_ruc=has_ruc,
            )
        )
    return rows


def to_frame(rows: Sequence[PortfolioLoanRow], downloaded_on: date | None) -> pd.DataFrame:
    """Tabla del Parquet: columnas de portfolio_loans más la fecha del padrón usado."""
    frame = pd.DataFrame([to_record(r) for r in rows])
    frame["start_month"] = pd.to_datetime(frame["start_month"]).dt.date
    frame["downloaded_on"] = downloaded_on
    return frame


def write_json(rows: Sequence[PortfolioLoanRow], path: Path, downloaded_on: date | None) -> None:
    """Copia versionada: un crédito por línea para que los cambios se lean en git."""
    day = None if downloaded_on is None else downloaded_on.isoformat()
    lines = [json.dumps({**to_record(r), "downloaded_on": day}, ensure_ascii=False) for r in rows]
    path.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")


def summary(rows: Sequence[PortfolioLoanRow], zones: Sequence[str]) -> list[str]:
    """Resumen para la consola: tamaño, proporción sin RUC y giros de algunas zonas."""
    lines = [
        f"{len(rows)} créditos, {sum(not r.has_ruc for r in rows) / len(rows):.1%} sin RUC, "
        f"S/ {sum(r.loan.amount for r in rows):,.0f} en total"
    ]
    for zone in zones:
        in_zone = [r.loan.business_type for r in rows if r.loan.zone == zone]
        top = pd.Series(in_zone, dtype=str).value_counts(normalize=True).head(5)
        mix = ", ".join(f"{k} {v:.0%}" for k, v in top.items())
        lines.append(f"  {zone}: {len(in_zone)} créditos; {mix}")
    return lines


def _downloaded_on(zones: pd.DataFrame) -> date | None:
    if "downloaded_on" not in zones.columns:
        return None
    days = pd.to_datetime(zones["downloaded_on"]).dropna()
    return None if days.empty else days.max().date()


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera la cartera sintética")
    parser.add_argument("--n", type=int, default=N_LOANS, help="número de créditos")
    parser.add_argument("--seed", type=int, default=SEED, help="semilla")
    parser.add_argument("--no-ruc-share", type=float, default=NO_RUC_SHARE, help="parte sin RUC")
    args = parser.parse_args()

    zones = pd.read_parquet(PROCESSED / "zones.parquet")
    companies = pd.read_parquet(PROCESSED / "sunat_companies.parquet")
    data = load_data(DATA_DIR)
    if data.is_demo:
        raise SystemExit("Sin catálogo real en data/: correr antes scripts/sunat_registry.py")
    rows = generate(
        zones, companies, data.context.seasonality, args.n, args.seed, args.no_ruc_share
    )
    day = _downloaded_on(zones)
    to_frame(rows, day).to_parquet(PROCESSED / PARQUET_NAME, index=False)
    write_json(rows, FALLBACK / JSON_NAME, day)
    for line in summary(rows, ["el_porvenir", "trujillo", "chepen", "viru"]):
        print(line)
    print(f"Escrito {PROCESSED / PARQUET_NAME} y {FALLBACK / JSON_NAME}")


if __name__ == "__main__":
    main()
