"""Cartera de créditos en Supabase (`portfolio_loans`).

Esquema: supabase/migrations/20261203000005_portfolio.sql. Hoy es la cartera sintética
de scripts/synthetic_portfolio.py, que carga scripts/load_portfolio.py. Sin nombres, DNI
ni RUC: del RUC solo se guarda `has_ruc`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from psycopg import Connection

from app.domain.contract import ClientProfile, LoanRequest

SYNTHETIC_SOURCE = "synthetic_portfolio"  # valor de portfolio_loans.source de la cartera sintética


@dataclass(frozen=True)
class PortfolioLoanRow:
    """Una fila de `portfolio_loans`: el crédito y lo que no entra en `LoanRequest`."""

    id: str  # uuid
    loan: LoanRequest
    has_ruc: bool
    is_synthetic: bool = True
    source: str = SYNTHETIC_SOURCE


_SELECT_PORTFOLIO = """
select id::text, business_type_id, zone_id, amount, term_months, annual_rate, start_month,
       strong_months, weak_months, no_income_months, typical_monthly_income,
       fixed_expenses, other_household_income, other_debt_payments, has_ruc, is_synthetic,
       source
from public.portfolio_loans
order by id
"""

_UPSERT_PORTFOLIO_LOAN = """
insert into public.portfolio_loans (
  id, business_type_id, zone_id, amount, term_months, annual_rate, start_month,
  strong_months, weak_months, no_income_months, typical_monthly_income, fixed_expenses,
  other_household_income, other_debt_payments, has_ruc, is_synthetic, source
)
values (%s, %s, %s, %s, %s, %s, %s, %s::smallint[], %s::smallint[], %s::smallint[],
        %s, %s, %s, %s, %s, %s, %s)
on conflict (id) do update set
  business_type_id = excluded.business_type_id,
  zone_id = excluded.zone_id,
  amount = excluded.amount,
  term_months = excluded.term_months,
  annual_rate = excluded.annual_rate,
  start_month = excluded.start_month,
  strong_months = excluded.strong_months,
  weak_months = excluded.weak_months,
  no_income_months = excluded.no_income_months,
  typical_monthly_income = excluded.typical_monthly_income,
  fixed_expenses = excluded.fixed_expenses,
  other_household_income = excluded.other_household_income,
  other_debt_payments = excluded.other_debt_payments,
  has_ruc = excluded.has_ruc,
  is_synthetic = excluded.is_synthetic,
  source = excluded.source
"""

_DELETE_STALE_PORTFOLIO = """
delete from public.portfolio_loans
where source = %s
  and not (id = any (%s::uuid[]))
"""


def _money(value: Decimal | float) -> float:
    return float(value)


def fetch_portfolio_rows(conn: Connection) -> list[PortfolioLoanRow]:
    """Todas las filas de la cartera, con su id (uuid en texto), ordenadas por id."""
    return [
        PortfolioLoanRow(
            id=loan_id,
            loan=LoanRequest(
                business_type=business_type,
                zone=zone,
                amount=_money(amount),
                term_months=int(term),
                annual_rate=float(rate),
                start_month=start,
                profile=ClientProfile(
                    strong_months=[int(m) for m in strong],
                    weak_months=[int(m) for m in weak],
                    no_income_months=[int(m) for m in no_income],
                    typical_monthly_income=_money(income),
                    fixed_expenses=_money(expenses),
                    other_household_income=_money(household),
                    other_debt_payments=_money(other_debt),
                ),
            ),
            has_ruc=bool(has_ruc),
            is_synthetic=bool(is_synthetic),
            source=source,
        )
        for (
            loan_id,
            business_type,
            zone,
            amount,
            term,
            rate,
            start,
            strong,
            weak,
            no_income,
            income,
            expenses,
            household,
            other_debt,
            has_ruc,
            is_synthetic,
            source,
        ) in conn.execute(_SELECT_PORTFOLIO).fetchall()
    ]


def fetch_portfolio(conn: Connection) -> list[LoanRequest]:
    """Todos los créditos de la cartera, ordenados por id (sin el id)."""
    return [row.loan for row in fetch_portfolio_rows(conn)]


def upsert_portfolio(conn: Connection, rows: Sequence[PortfolioLoanRow]) -> None:
    """Agrega o actualiza créditos por id."""
    with conn.cursor() as cur:
        cur.executemany(
            _UPSERT_PORTFOLIO_LOAN,
            [
                (
                    r.id,
                    r.loan.business_type,
                    r.loan.zone,
                    r.loan.amount,
                    r.loan.term_months,
                    r.loan.annual_rate,
                    r.loan.start_month,
                    r.loan.profile.strong_months,
                    r.loan.profile.weak_months,
                    r.loan.profile.no_income_months,
                    r.loan.profile.typical_monthly_income,
                    r.loan.profile.fixed_expenses,
                    r.loan.profile.other_household_income,
                    r.loan.profile.other_debt_payments,
                    r.has_ruc,
                    r.is_synthetic,
                    r.source,
                )
                for r in rows
            ],
        )


def delete_stale_portfolio(
    conn: Connection, keep: Sequence[PortfolioLoanRow], source: str = SYNTHETIC_SOURCE
) -> int:
    """Borra los créditos de `source` que ya no están en `keep`; devuelve cuántos borró."""
    cur = conn.execute(_DELETE_STALE_PORTFOLIO, (source, [r.id for r in keep]))
    return cur.rowcount
