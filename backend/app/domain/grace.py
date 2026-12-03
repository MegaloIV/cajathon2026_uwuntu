"""Período de gracia en los meses sin ingreso del ciclo productivo.

Entrevista con el mentor: entre la siembra y la cosecha el negocio no vende.
- Gracia **total**: no paga nada esos meses.
- Gracia **parcial**: paga solo los intereses, si el hogar los puede cubrir con
  sus otros ingresos (por ejemplo, la bodega del cónyuge).
El capital se recupera desde la cosecha; el optimizador mantiene VP ≥ VP fijo.
"""

from dataclasses import dataclass

import numpy as np

from app.domain.cash_flow import household_balance
from app.domain.contract import GracePeriod, GraceType, LoanRequest
from app.domain.metrics import monthly_rate


@dataclass(frozen=True)
class GracePlan:
    """Qué meses del plazo van con gracia y de qué tipo."""

    kind: GraceType
    mask: np.ndarray  # (T,) bool


def plan_grace(req: LoanRequest, has_income: np.ndarray) -> GracePlan | None:
    """Gracia en los meses del plazo sin ingreso del negocio; None si no hay ninguno.

    Parcial si el balance del hogar (otros ingresos − gastos − otras cuotas)
    cubre los intereses del monto prestado; si no, total.
    """
    mask = ~np.asarray(has_income, dtype=bool)
    if not mask.any():
        return None
    interest = req.amount * monthly_rate(req.annual_rate)
    kind: GraceType = "partial" if household_balance(req.profile) >= interest else "full"
    return GracePlan(kind=kind, mask=mask)


def grace_period(plan: GracePlan | None, months: list[str]) -> GracePeriod | None:
    """GracePeriod del contrato con las etiquetas "YYYY-MM" de los meses con gracia."""
    if plan is None:
        return None
    return GracePeriod(
        kind=plan.kind, months=[m for m, g in zip(months, plan.mask, strict=True) if g]
    )
