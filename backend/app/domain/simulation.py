"""Monte Carlo del excedente del hogar, vectorizado.

Los mismos números aleatorios se usan en todos los escenarios: así la
diferencia entre escenarios se debe solo al golpe climático y no al azar.
"""

import numpy as np

from app.domain.cash_flow import drop_by_scenario, expected_business_income, household_balance
from app.domain.contract import DataContext, LoanRequest, Parameters

# Valores por defecto de la variación del ingreso, para los giros sin estimación en
# `DataContext.income_volatility` (la calibra scripts/bayes_seasonality.py).
SIGMA_MONTH = 0.20  # variación del ingreso de un mes a otro
SIGMA_YEAR = 0.10  # año mejor o peor para todo el negocio
SHOCK_DISPERSION = 0.5  # el golpe real va de 50 % a 150 % del esperado


def _lognormal_mean_one(
    rng: np.random.Generator, sigma: float, size: tuple[int, ...]
) -> np.ndarray:
    return rng.lognormal(mean=-(sigma**2) / 2, sigma=sigma, size=size)


def simulate_surplus(req: LoanRequest, ctx: DataContext, p: Parameters) -> np.ndarray:
    """Excedente simulado del hogar. Forma (E, N, T), escenarios en orden ESCENARIOS."""
    rng = np.random.default_rng(p.seed)
    income = expected_business_income(req, ctx)  # (T,)
    drop = drop_by_scenario(req, ctx)  # (E, T)
    n, t = p.n_paths, req.term_months

    sigma_month, sigma_year = ctx.income_volatility.get(
        req.business_type, (SIGMA_MONTH, SIGMA_YEAR)
    )
    noise = _lognormal_mean_one(rng, sigma_month, (1, n, t)) * _lognormal_mean_one(
        rng, sigma_year, (1, n, 1)
    )
    intensity = rng.uniform(1 - SHOCK_DISPERSION, 1 + SHOCK_DISPERSION, (1, n, 1))
    simulated_drop = np.clip(drop[:, None, :] * intensity, 0.0, 1.0)

    business = income[None, None, :] * noise * (1 - simulated_drop)
    return business + household_balance(req.profile)
