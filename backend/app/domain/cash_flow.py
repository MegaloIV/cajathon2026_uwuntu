"""Flujo esperado del hogar en cada escenario climático."""

import numpy as np

from app.domain.contract import SCENARIOS, ClientProfile, DataContext, LoanRequest
from app.domain.season import monthly_factors, months_in_term


def expected_business_income(req: LoanRequest, ctx: DataContext) -> np.ndarray:
    """Ingreso del negocio en el escenario normal, por mes del plazo. Forma (T,)."""
    idx, _ = months_in_term(req.start_month, req.term_months)
    f = monthly_factors(req.profile, ctx.seasonality[req.business_type])
    return req.profile.typical_monthly_income * f[idx]


def rain_profile(zone: str, ctx: DataContext) -> np.ndarray:
    """Riesgo de la zona por mes reescalado a 0..1: dónde cae el golpe en el año."""
    risk = np.asarray(ctx.zone_monthly_risk[zone], dtype=float)
    peak = risk.max()
    return risk / peak if peak > 0 else np.zeros(12)


def drop_by_scenario(req: LoanRequest, ctx: DataContext) -> np.ndarray:
    """Caída proporcional del ingreso del negocio. Forma (E, T), orden ESCENARIOS.

    golpe[escenario][giro] × exposición de la zona, concentrado en los meses de
    lluvia de la zona.
    """
    idx, _ = months_in_term(req.start_month, req.term_months)
    shape = rain_profile(req.zone, ctx)[idx]
    exposure = ctx.zone_exposure[req.zone]
    shocks = np.array([ctx.shock[sc][req.business_type] for sc in SCENARIOS])
    return np.clip(shocks[:, None] * exposure * shape[None, :], 0.0, 1.0)


def household_balance(profile: ClientProfile) -> float:
    """Lo que entra o sale del hogar cada mes aparte del negocio.

    Otros ingresos del hogar − gastos fijos − cuotas de otros créditos.
    """
    return profile.other_household_income - profile.fixed_expenses - profile.other_debt_payments


def expected_surplus(req: LoanRequest, ctx: DataContext) -> np.ndarray:
    """Excedente del hogar = negocio × (1 − caída) + balance del hogar. Forma (E, T)."""
    income = expected_business_income(req, ctx)
    drop = drop_by_scenario(req, ctx)
    return income[None, :] * (1 - drop) + household_balance(req.profile)
