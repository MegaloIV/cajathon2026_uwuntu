"""Cartera de créditos al arrancar: Supabase, o la copia local, o la de demostración.

Orden de respaldo (el primero que tenga créditos dentro del catálogo cargado):
1. Supabase (`portfolio_loans`), si hay pool y responde;
2. `data/processed/portfolio.parquet` (salida de scripts/synthetic_portfolio.py);
3. `data/fallback/portfolio.json` (copia versionada, para el VPS y CI);
4. la cartera en memoria de `datasets/demo.py` (`demo_portfolio`).

Con el catálogo de demostración (sin datos procesados, como en los tests de la API) se usa
siempre la cartera de demostración: la guardada usa giros y zonas reales.

Ningún crédito con un giro o una zona fuera del catálogo cargado llega al motor, ni uno con
datos imposibles (monto, plazo, tasa o montos del perfil fuera del rango que acepta la API,
NaN o infinitos, meses fuera de 1..12 o repetidos, un mes fuerte y flojo a la vez): se
descartan y se avisa en `notices`. Un archivo ilegible también se avisa.

Cada crédito conserva su id (`PortfolioEntry`): el uuid de `portfolio_loans` o el del archivo;
si el archivo no lo trae, o la cartera es la de demostración, uno estable derivado de sus datos
(`domain/collection.stable_loan_ids`). Sirve para la cobranza prioritaria.
"""

import json
import logging
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout

from app.datasets.context import LoadedData
from app.datasets.demo import PORTFOLIO_NOTICE, demo_portfolio
from app.db.pool import Pool
from app.db.portfolio import SYNTHETIC_SOURCE, PortfolioLoanRow, fetch_portfolio_rows
from app.domain.collection import stable_loan_ids
from app.domain.contract import ClientProfile, LoanRequest

logger = logging.getLogger(__name__)

PARQUET_NAME = "portfolio.parquet"
JSON_NAME = "portfolio.json"

# Columnas del Parquet y del JSON (iguales a las de portfolio_loans).
COLUMNS = (
    "id",
    "business_type_id",
    "zone_id",
    "amount",
    "term_months",
    "annual_rate",
    "start_month",
    "strong_months",
    "weak_months",
    "no_income_months",
    "typical_monthly_income",
    "fixed_expenses",
    "other_household_income",
    "other_debt_payments",
    "has_ruc",
    "is_synthetic",
    "source",
)

SYNTHETIC_NOTICE = (
    "Cartera sintética: {n} créditos generados con scripts/synthetic_portfolio.py sobre el "
    "padrón SUNAT (zona y giro) y la temporada BCRP de cada giro, {origin}. No son clientes "
    "de la Caja."
)
IN_MEMORY_NOTICE = (
    "Cartera sintética en memoria: {n} créditos generados al arrancar sobre el catálogo "
    "cargado (sin mezcla de giros por zona ni clientes sin RUC), porque no hay cartera "
    "guardada. No son clientes de la Caja."
)
DB_DOWN_NOTICE = "Supabase no respondió al cargar la cartera: se usa la copia local."
DISCARDED_NOTICE = (
    "Se descartaron {k} créditos de la cartera ({origin}) con un giro o una zona fuera del "
    "catálogo cargado."
)
INVALID_NOTICE = (
    "Se descartaron {k} créditos de la cartera ({origin}) con datos fuera de rango (monto, "
    "plazo, tasa, meses o montos del perfil)."
)
UNREADABLE_NOTICE = "No se pudo leer la cartera {name}: se prueba la copia siguiente."

# Los mismos rangos que acepta la API en POST /schedules (schemas/schedules.py).
MAX_AMOUNT = 1_000_000.0
MAX_TERM_MONTHS = 60
MAX_ANNUAL_RATE = 3.0

_ORIGIN_DB = "leídos de Supabase"
_ORIGIN_PARQUET = f"leídos de data/processed/{PARQUET_NAME}"
_ORIGIN_JSON = f"leídos de la copia de respaldo data/fallback/{JSON_NAME}"


@dataclass(frozen=True)
class PortfolioEntry:
    """Un crédito de la cartera en memoria y su id (uuid en texto)."""

    id: str
    loan: LoanRequest


def _months(value: Iterable[Any] | None) -> list[int]:
    return [] if value is None else [int(m) for m in value]


def _record_id(value: object) -> str:
    """Id del registro, o "" si falta (None, NaN o vacío)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def row_from_record(r: Mapping[str, Any]) -> PortfolioLoanRow:
    """Fila de la cartera a partir de un registro del Parquet o del JSON.

    Sin `id` en el registro queda "": `read_portfolio_file` le pone uno estable.
    """
    return PortfolioLoanRow(
        id=_record_id(r.get("id")),
        loan=LoanRequest(
            business_type=str(r["business_type_id"]),
            zone=str(r["zone_id"]),
            amount=float(r["amount"]),
            term_months=int(r["term_months"]),
            annual_rate=float(r["annual_rate"]),
            start_month=_as_date(r["start_month"]),
            profile=ClientProfile(
                strong_months=_months(r["strong_months"]),
                weak_months=_months(r["weak_months"]),
                no_income_months=_months(r["no_income_months"]),
                typical_monthly_income=float(r["typical_monthly_income"]),
                fixed_expenses=float(r["fixed_expenses"]),
                other_household_income=float(r["other_household_income"]),
                other_debt_payments=float(r["other_debt_payments"]),
            ),
        ),
        has_ruc=bool(r["has_ruc"]),
        is_synthetic=bool(r.get("is_synthetic", True)),
        source=str(r.get("source", SYNTHETIC_SOURCE)),
    )


def to_record(row: PortfolioLoanRow) -> dict[str, Any]:
    """Registro del Parquet o del JSON (fecha en ISO, meses como listas)."""
    loan, profile = row.loan, row.loan.profile
    return {
        "id": row.id,
        "business_type_id": loan.business_type,
        "zone_id": loan.zone,
        "amount": loan.amount,
        "term_months": loan.term_months,
        "annual_rate": loan.annual_rate,
        "start_month": loan.start_month.isoformat(),
        "strong_months": list(profile.strong_months),
        "weak_months": list(profile.weak_months),
        "no_income_months": list(profile.no_income_months),
        "typical_monthly_income": profile.typical_monthly_income,
        "fixed_expenses": profile.fixed_expenses,
        "other_household_income": profile.other_household_income,
        "other_debt_payments": profile.other_debt_payments,
        "has_ruc": row.has_ruc,
        "is_synthetic": row.is_synthetic,
        "source": row.source,
    }


def read_portfolio_file(path: Path) -> list[PortfolioLoanRow]:
    """Filas de `portfolio.parquet` o `portfolio.json`, cada una con su id.

    Las que no traen `id` reciben uno estable derivado de sus datos (`stable_loan_ids`).
    """
    if path.suffix == ".parquet":
        records = pd.read_parquet(path).to_dict("records")
    else:
        records = json.loads(path.read_text(encoding="utf-8"))
    rows = [
        row_from_record({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in r.items()})
        for r in records
    ]
    missing = [i for i, row in enumerate(rows) if not row.id]
    derived = stable_loan_ids([rows[i].loan for i in missing])
    for i, loan_id in zip(missing, derived, strict=True):
        rows[i] = replace(rows[i], id=loan_id)
    return rows


def loan_problem(loan: LoanRequest) -> str | None:
    """Qué tiene de imposible un crédito guardado, o None si el motor lo puede usar."""
    p = loan.profile
    amounts = (p.typical_monthly_income, p.fixed_expenses)
    extras = (p.other_household_income, p.other_debt_payments)
    if not (math.isfinite(loan.amount) and 0 < loan.amount <= MAX_AMOUNT):
        return f"monto fuera de rango: {loan.amount}"
    if not 1 <= loan.term_months <= MAX_TERM_MONTHS:
        return f"plazo fuera de rango: {loan.term_months}"
    if not (math.isfinite(loan.annual_rate) and 0 < loan.annual_rate < MAX_ANNUAL_RATE):
        return f"tasa fuera de rango: {loan.annual_rate}"
    if not all(math.isfinite(x) and x >= 0 for x in (*amounts, *extras)):
        return "montos del perfil negativos o no finitos"
    if p.typical_monthly_income <= 0:
        return "ingreso típico en cero"
    months = (p.strong_months, p.weak_months, p.no_income_months)
    if any(m not in range(1, 13) for group in months for m in group):
        return "meses fuera de 1..12"
    if any(len(set(group)) != len(group) for group in months):
        return "meses repetidos"
    if set(p.strong_months) & set(p.weak_months):
        return "un mes fuerte y flojo a la vez"
    return None


def _valid(entries: Sequence[PortfolioEntry]) -> tuple[list[PortfolioEntry], int]:
    valid = [e for e in entries if loan_problem(e.loan) is None]
    return valid, len(entries) - len(valid)


def _in_catalog(
    entries: Sequence[PortfolioEntry], data: LoadedData
) -> tuple[list[PortfolioEntry], int]:
    types = {t.id for t in data.business_types}
    zones = {z.id for z in data.zones}
    valid = [e for e in entries if e.loan.business_type in types and e.loan.zone in zones]
    return valid, len(entries) - len(valid)


def _entries(rows: Sequence[PortfolioLoanRow]) -> list[PortfolioEntry]:
    return [PortfolioEntry(id=row.id, loan=row.loan) for row in rows]


def _with_stable_ids(loans: Sequence[LoanRequest]) -> list[PortfolioEntry]:
    return [
        PortfolioEntry(id=loan_id, loan=loan)
        for loan_id, loan in zip(stable_loan_ids(loans), loans, strict=True)
    ]


def _from_db(pool: Pool | None, notices: list[str]) -> list[PortfolioEntry]:
    if pool is None:
        return []
    try:
        with pool.connection() as conn:
            rows = fetch_portfolio_rows(conn)
    except (PsycopgError, PoolTimeout):
        logger.warning("Supabase no respondió al cargar la cartera", exc_info=True)
        notices.append(DB_DOWN_NOTICE)
        return []
    if not rows:
        logger.info("portfolio_loans está vacía: se prueba la copia local")
    return _entries(rows)


def _from_file(path: Path, notices: list[str]) -> list[PortfolioEntry]:
    if not path.is_file():
        return []
    try:
        return _entries(read_portfolio_file(path))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        logger.warning("No se pudo leer %s; se prueba la siguiente copia", path, exc_info=True)
        notices.append(UNREADABLE_NOTICE.format(name=path.name))
        return []


def _in_memory(data: LoadedData) -> tuple[list[PortfolioEntry], list[str]]:
    if data.is_demo:
        loans = demo_portfolio()
        return _with_stable_ids(loans), [PORTFOLIO_NOTICE.format(n=len(loans))]
    loans = demo_portfolio(
        seasonality=data.context.seasonality,
        zone_weights={z.id: max(z.active_companies, 1) for z in data.zones},
    )
    return _with_stable_ids(loans), [IN_MEMORY_NOTICE.format(n=len(loans))]


def load_portfolio_entries(
    pool: Pool | None, data_dir: Path, data: LoadedData
) -> tuple[list[PortfolioEntry], list[str]]:
    """Cartera con el id de cada crédito, y los avisos sobre su origen."""
    if data.is_demo:
        return _in_memory(data)

    notices: list[str] = []
    sources = (
        (_ORIGIN_DB, lambda: _from_db(pool, notices)),
        (_ORIGIN_PARQUET, lambda: _from_file(data_dir / "processed" / PARQUET_NAME, notices)),
        (_ORIGIN_JSON, lambda: _from_file(data_dir / "fallback" / JSON_NAME, notices)),
    )
    for origin, read in sources:
        entries, invalid = _valid(read())
        if invalid:
            logger.warning("%d créditos con datos fuera de rango (%s)", invalid, origin)
            notices.append(INVALID_NOTICE.format(k=invalid, origin=origin))
        entries, discarded = _in_catalog(entries, data)
        if discarded:
            logger.warning("%d créditos fuera del catálogo (%s)", discarded, origin)
            notices.append(DISCARDED_NOTICE.format(k=discarded, origin=origin))
        if entries:
            logger.info("Cartera: %d créditos, %s", len(entries), origin)
            return entries, [SYNTHETIC_NOTICE.format(n=len(entries), origin=origin), *notices]

    entries, memory_notices = _in_memory(data)
    return entries, [*memory_notices, *notices]


def load_portfolio(
    pool: Pool | None, data_dir: Path, data: LoadedData
) -> tuple[list[LoanRequest], list[str]]:
    """Cartera para el backtest y la planificación (sin ids), y los avisos sobre su origen."""
    entries, notices = load_portfolio_entries(pool, data_dir, data)
    return [e.loan for e in entries], notices
