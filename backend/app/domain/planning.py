"""Planificación mensual de metas y cobranza por zona."""

from datetime import date

from app.domain.contract import DataContext, EnfenStatus, LoanRequest, Parameters, ZoneMonthPlan
from app.domain.metrics import balances, fixed_installment
from app.domain.scenarios import scenario_probabilities
from app.domain.season import months_in_term


def plan_zones(
    portfolio: list[LoanRequest],
    status: EnfenStatus,
    ctx: DataContext,
    p: Parameters,
    start: date,
    months: int = 12,
) -> list[ZoneMonthPlan]:
    """Una fila por zona y mes, con saldo al inicio del mes según el método francés.

    Las fórmulas de metas y cobranza son supuestos a calibrar con la Caja:
    bajar metas en meses lluviosos de zonas expuestas y dedicar más esfuerzo a
    cobranza, según el mentor. El saldo suma capital vigente, sin multiplicarlo
    por riesgo; fuera del plazo no aporta. El día de start se ignora.
    """
    if months <= 0:
        raise ValueError("El horizonte debe ser de al menos un mes")
    threshold = p.zone_alert_threshold
    if not 0 < threshold < 1:
        raise ValueError("El umbral de alerta debe estar entre cero y uno, sin incluirlos")
    baseline = 1.0 - scenario_probabilities("inactive", ctx)["normal"]
    if baseline <= 0:
        raise ValueError("El estado inactivo debe tener probabilidad de escenario adverso")
    factor = (1.0 - scenario_probabilities(status, ctx)["normal"]) / baseline
    indices, labels = months_in_term(start, months)
    exposure: dict[tuple[str, str], float] = {}
    for req in portfolio:
        if req.zone not in ctx.zone_exposure:
            continue
        installment = fixed_installment(req.amount, req.annual_rate, req.term_months)
        outstanding = balances(req.amount, req.annual_rate, [installment] * req.term_months)
        _, loan_months = months_in_term(req.start_month, req.term_months)
        for month, balance in zip(loan_months, outstanding, strict=True):
            key = (req.zone, month)
            exposure[key] = exposure.get(key, 0.0) + float(balance)
    rows: list[ZoneMonthPlan] = []
    for zone in sorted(ctx.zone_exposure):
        for index, month in zip(indices, labels, strict=True):
            risk = min(1.0, float(ctx.zone_monthly_risk[zone][index]) * factor)
            target = (
                1.0
                if risk < threshold
                else max(0.2, 1 - 0.8 * (risk - threshold) / (1 - threshold))
            )
            rows.append(
                ZoneMonthPlan(
                    zone=zone,
                    month=month,
                    risk=risk,
                    exposed_portfolio=exposure.get((zone, month), 0.0),
                    lending_target_factor=target,
                    collection_weight=0.2 + 0.6 * min(1.0, risk / (2 * threshold)),
                )
            )
    return rows
