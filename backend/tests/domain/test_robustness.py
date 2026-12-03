"""El motor rechaza entradas imposibles en vez de devolver NaN o reventar.

Son los hallazgos de los tests adversariales del 03/12/2026
([matias.md](../../../docs/backend/matias.md)): la API y los cargadores ya frenan
estas entradas, pero el motor tiene que protegerse solo, porque también se usa
desde un notebook y desde los scripts.
"""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.contract import ClientProfile, DataContext, LoanRequest, Parameters
from app.domain.engine import generate_schedules
from app.domain.restructuring import simulate_restructuring
from app.domain.scenarios import scenario_probabilities
from app.domain.season import monthly_factors, months_in_term

FLAT = np.ones(12)


def _with_profile(req: LoanRequest, **changes: object) -> LoanRequest:
    return replace(req, profile=replace(req.profile, **changes))


# --- escenarios -------------------------------------------------------------


@pytest.mark.parametrize("bad", [float("nan"), -0.5, float("inf")])
def test_scenario_probabilities_rejects_non_finite_or_negative_base(
    ctx: DataContext, bad: float
) -> None:
    broken = replace(ctx, base_probabilities={**ctx.base_probabilities, "heavy_rains": bad})
    with pytest.raises(ValueError):
        scenario_probabilities("alert", broken)


def test_scenario_probabilities_still_sums_one(ctx: DataContext) -> None:
    probs = scenario_probabilities("alert", ctx)
    assert sum(probs.values()) == pytest.approx(1.0)


# --- temporada --------------------------------------------------------------


@pytest.mark.parametrize(
    "seasonality",
    [
        [float("nan")] + [1.0] * 11,
        [-5.0] + [2.0] * 11,
        [float("inf")] + [1.0] * 11,
    ],
)
def test_monthly_factors_rejects_non_finite_or_negative_seasonality(
    seasonality: list[float],
) -> None:
    profile = ClientProfile([], [], [], 1000.0, 500.0)
    with pytest.raises(ValueError):
        monthly_factors(profile, np.array(seasonality))


def test_monthly_factors_keeps_average_one_with_valid_input() -> None:
    f = monthly_factors(ClientProfile([], [], [], 1000.0, 500.0), FLAT)
    assert f[f > 0].mean() == pytest.approx(1.0)


# --- plazo ------------------------------------------------------------------


def test_months_in_term_rejects_a_term_past_year_9999() -> None:
    with pytest.raises(ValueError):
        months_in_term(date(9999, 12, 1), 3)


def test_months_in_term_rejects_a_non_positive_term() -> None:
    with pytest.raises(ValueError):
        months_in_term(date(2027, 1, 1), 0)


def test_months_in_term_allows_the_last_valid_month() -> None:
    _, labels = months_in_term(date(9999, 10, 1), 3)
    assert labels == ["9999-10", "9999-11", "9999-12"]


# --- perfiles imposibles ----------------------------------------------------


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), -1.0])
def test_generate_schedules_rejects_non_finite_income(
    ctx: DataContext, parameters: Parameters, shoemaker_request: LoanRequest, bad: float
) -> None:
    with pytest.raises(ValueError):
        generate_schedules(
            _with_profile(shoemaker_request, typical_monthly_income=bad), "alert", ctx, parameters
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"fixed_expenses": -1.0},
        {"other_household_income": float("nan")},
        {"other_debt_payments": float("inf")},
        {"no_income_months": list(range(1, 13))},
        {"strong_months": [3, 4], "no_income_months": [4, 5]},
    ],
)
def test_generate_schedules_rejects_impossible_profiles(
    ctx: DataContext,
    parameters: Parameters,
    shoemaker_request: LoanRequest,
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        generate_schedules(_with_profile(shoemaker_request, **changes), "alert", ctx, parameters)


def test_generate_schedules_rejects_non_finite_amount(
    ctx: DataContext, parameters: Parameters, shoemaker_request: LoanRequest
) -> None:
    with pytest.raises(ValueError):
        generate_schedules(
            replace(shoemaker_request, amount=float("inf")), "alert", ctx, parameters
        )


# --- reprogramación ---------------------------------------------------------


def test_reported_installment_is_one_the_client_actually_pays() -> None:
    """Con una cuota enorme el plazo cae a un mes: lo informado tiene que ser real."""
    options = simulate_restructuring(
        outstanding_principal=10000.0,
        total_debt=12000.0,
        annual_rate=0.35,
        affordable_installment=1e7,
        refinance_term_months=24,
        start_month=date(2027, 1, 1),
    )
    for option in options:
        paid = [payment for _, payment, _ in option.installments]
        assert option.regular_installment in paid, (
            f"{option.kind}: informa {option.regular_installment} y paga {paid}"
        )
