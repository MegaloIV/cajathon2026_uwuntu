"""Punto de entrada del motor: lo que llama la API."""

from dataclasses import replace
from math import isfinite

import numpy as np

from app.domain.cash_flow import expected_business_income
from app.domain.contract import (
    SCENARIOS,
    DataContext,
    EnfenStatus,
    LoanRequest,
    Parameters,
    PlanB,
    Schedule,
    ScheduleResult,
    ScheduleType,
)
from app.domain.early_warning import early_warning
from app.domain.grace import GracePlan, grace_period, plan_grace
from app.domain.metrics import (
    client_total_cost,
    fixed_installment,
    lender_pv,
    p_late,
    payment_pressure,
    recovery_month,
)
from app.domain.optimizer import optimize_seasonal, round_installments
from app.domain.plan_b import plan_b
from app.domain.scenarios import scenario_probabilities
from app.domain.season import months_in_term
from app.domain.simulation import simulate_surplus

PLAN_B_NOT_OFFERED_NOTICE = (
    "El plan B no se ofrece: en esta zona no reduce la presión de pago en un Niño fuerte "
    "frente al cronograma estacional."
)


def _validate(req: LoanRequest, ctx: DataContext) -> None:
    if req.business_type not in ctx.seasonality:
        raise ValueError(f"Giro sin datos en el contexto: {req.business_type!r}")
    if req.zone not in ctx.zone_exposure:
        raise ValueError(f"Zona sin datos en el contexto: {req.zone!r}")
    if req.amount <= 0 or req.term_months <= 0:
        raise ValueError("Monto y plazo deben ser positivos")
    if not isfinite(req.amount) or not isfinite(req.annual_rate):
        raise ValueError("Monto y TEA deben ser finitos")
    profile = req.profile
    declared = {
        "el ingreso típico": profile.typical_monthly_income,
        "los gastos fijos": profile.fixed_expenses,
        "los otros ingresos del hogar": profile.other_household_income,
        "las cuotas de otros créditos": profile.other_debt_payments,
    }
    for label, value in declared.items():
        if not isfinite(value) or value < 0:
            raise ValueError(f"Valor inválido en {label}: debe ser finito y no negativo")
    if len(set(profile.no_income_months)) >= 12:
        raise ValueError("El perfil no deja ningún mes con ingreso del negocio")
    month = profile.evaluation_month
    if month is not None:
        if not 1 <= month <= 12:
            raise ValueError(f"El mes de evaluación debe estar entre 1 y 12: {month}")
        if month in profile.no_income_months:
            raise ValueError(f"El mes de evaluación ({month}) es un mes sin ingreso del negocio")
    contradictory = sorted(set(profile.no_income_months) & set(profile.strong_months))
    if contradictory:
        raise ValueError(f"Meses declarados fuertes y sin ingreso a la vez: {contradictory}")


def _build(
    kind: ScheduleType,
    installments: np.ndarray,
    months: list[str],
    req: LoanRequest,
    surplus: np.ndarray,
    probs: dict[str, float],
    grace: GracePlan | None = None,
    reserve: PlanB | None = None,
) -> Schedule:
    p_sc = p_late(installments, surplus)
    pressure_sc = payment_pressure(installments, surplus)
    if reserve is not None:
        accepted = np.array([value for _, value in reserve.installments_if_accepted])
        stressed = p_late(accepted, surplus)
        stressed_pressure = payment_pressure(accepted, surplus)
        for i, scenario in enumerate(SCENARIOS):
            if scenario != "normal":
                p_sc[i] = stressed[i]
                pressure_sc[i] = stressed_pressure[i]
    p_late_by_scenario = {sc: float(p_sc[i]) for i, sc in enumerate(SCENARIOS)}
    pressure_by_scenario = {sc: float(pressure_sc[i]) for i, sc in enumerate(SCENARIOS)}
    interest_only = (
        grace.mask if grace is not None and grace.kind == "partial" else np.zeros(len(months), bool)
    )
    return Schedule(
        kind=kind,
        installments=[
            (m, float(c), bool(io))
            for m, c, io in zip(months, installments, interest_only, strict=True)
        ],
        grace_period=grace_period(grace, months),
        lender_pv=lender_pv(installments, req.annual_rate),
        client_total_cost=client_total_cost(installments),
        p_late=p_late_by_scenario,
        p_late_weighted=min(1.0, sum(probs[sc] * p_late_by_scenario[sc] for sc in SCENARIOS)),
        plan_b=reserve,
        recovery_time_months=recovery_month(installments, req.annual_rate, req.amount),
        p_payment_pressure=pressure_by_scenario,
        p_payment_pressure_weighted=min(
            1.0, sum(probs[sc] * pressure_by_scenario[sc] for sc in SCENARIOS)
        ),
    )


def generate_schedules(
    req: LoanRequest, status: EnfenStatus, ctx: DataContext, p: Parameters
) -> ScheduleResult:
    """Los 3 cronogramas con su riesgo y una oferta de plan B sujeta a aceptación."""
    _validate(req, ctx)
    probs = scenario_probabilities(status, ctx)
    _, months = months_in_term(req.start_month, req.term_months)
    surplus = simulate_surplus(req, ctx, p)  # (E, N, T)

    fixed_installments = round_installments(
        np.full(req.term_months, fixed_installment(req.amount, req.annual_rate, req.term_months))
    )
    has_income = expected_business_income(req, ctx) > 0
    grace = plan_grace(req, has_income)
    seasonal = optimize_seasonal(
        fixed_installments,
        req.annual_rate,
        surplus[SCENARIOS.index("normal")],
        has_income,
        p,
        grace,
    )

    reserve = plan_b(
        req,
        ctx,
        p,
        seasonal.installments,
        fixed_installments,
        surplus,
        grace,
    )

    seasonal_schedule = _build(
        "seasonal", seasonal.installments, months, req, surplus, probs, grace
    )
    reserve_schedule = _build(
        "seasonal_plan_b", seasonal.installments, months, req, surplus, probs, grace, reserve
    )
    notices = list(seasonal.notices)
    if reserve is not None and not (
        reserve_schedule.p_payment_pressure["strong_nino"]
        < seasonal_schedule.p_payment_pressure["strong_nino"]
    ):
        reserve_schedule = replace(seasonal_schedule, kind="seasonal_plan_b")
        notices.append(PLAN_B_NOT_OFFERED_NOTICE)

    return ScheduleResult(
        scenarios=probs,
        enfen_status=status,
        early_warning=early_warning(req, ctx, p),
        schedules=[
            _build("fixed", fixed_installments, months, req, surplus, probs),
            seasonal_schedule,
            reserve_schedule,
        ],
        notices=notices,
    )
