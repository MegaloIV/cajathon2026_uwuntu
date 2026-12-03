"""Oferta de reserva sujeta a disparador y aceptación del cliente.

Si el cliente acepta, se recalcula el cronograma para que sea pagable con el
flujo del Niño en los meses de lluvia, sin que la Caja pierda valor. Se usa el
mismo optimizador estacional y su orden de respaldo cuando falta capacidad.
"""

import numpy as np

from app.domain.cash_flow import expected_business_income
from app.domain.contract import SCENARIOS, DataContext, LoanRequest, Parameters, PlanB
from app.domain.early_warning import risk_in_term
from app.domain.grace import GracePlan
from app.domain.optimizer import minimum_installment, optimize_seasonal
from app.domain.season import months_in_term


def plan_b(
    req: LoanRequest,
    ctx: DataContext,
    p: Parameters,
    seasonal_installments: np.ndarray,
    fixed_installments: np.ndarray,
    surplus: np.ndarray,
    grace: GracePlan | None = None,
) -> PlanB | None:
    """Simula las cuotas si el cliente acepta, sin modificar el cronograma vigente."""
    risk = risk_in_term(req, ctx) >= p.zone_alert_threshold
    if not risk.any():
        return None

    # Conserva el flujo normal fuera de la lluvia y no modifica la simulación original.
    stressed_surplus = np.where(
        risk,
        surplus[SCENARIOS.index("strong_nino")],
        surplus[SCENARIOS.index("normal")],
    )
    accepted = optimize_seasonal(
        fixed_installments,
        req.annual_rate,
        stressed_surplus,
        expected_business_income(req, ctx) > 0,
        p,
        grace,
    ).installments
    minimum = minimum_installment(float(fixed_installments[0]))
    _, months = months_in_term(req.start_month, req.term_months)
    return PlanB(
        trigger="Alerta del ENFEN o declaratoria de emergencia en la zona",
        zone=req.zone,
        activatable_months=[months[i] for i in np.flatnonzero(risk)],
        minimum_installment=minimum,
        recovery_months=[
            months[i] for i in np.flatnonzero(accepted - seasonal_installments > 0.01)
        ],
        installments_if_accepted=[
            (month, float(value)) for month, value in zip(months, accepted, strict=True)
        ],
    )
