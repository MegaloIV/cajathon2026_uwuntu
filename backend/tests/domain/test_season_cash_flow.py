from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.cash_flow import (
    drop_by_scenario,
    expected_business_income,
    expected_surplus,
)
from app.domain.contract import ClientProfile
from app.domain.season import monthly_factors, months_in_term


def test_months_in_term_cross_the_year():
    idx, labels = months_in_term(date(2026, 11, 1), 4)
    assert idx.tolist() == [10, 11, 0, 1]
    assert labels == ["2026-11", "2026-12", "2027-01", "2027-02"]


def _profile(**changes) -> ClientProfile:
    base = ClientProfile([], [], [], 5_000.0, 2_000.0)
    return replace(base, **changes)


def test_without_client_info_uses_business_type(ctx):
    f = monthly_factors(_profile(), ctx.seasonality["footwear"])
    np.testing.assert_allclose(f, ctx.seasonality["footwear"])


def test_declared_months_shift_the_profile(ctx):
    business_type = ctx.seasonality["footwear"]
    f = monthly_factors(_profile(strong_months=[6], weak_months=[1]), business_type)
    assert f[5] > business_type[5]  # junio sube
    assert f[0] < business_type[0]  # enero baja
    assert f.mean() == pytest.approx(1.0)


def test_no_income_months_are_zero(ctx):
    f = monthly_factors(_profile(no_income_months=[8, 9, 10]), ctx.seasonality["agriculture"])
    assert np.all(f[[7, 8, 9]] == 0)
    assert f[f > 0].mean() == pytest.approx(1.0)


def test_month_out_of_range(ctx):
    with pytest.raises(ValueError):
        monthly_factors(_profile(strong_months=[13]), ctx.seasonality["footwear"])


def test_normal_scenario_has_no_shock(ctx, shoemaker_request):
    drop = drop_by_scenario(shoemaker_request, ctx)
    assert drop.shape == (4, 12)
    assert np.all(drop[0] == 0)
    # cada escenario golpea al menos tanto como el anterior
    assert np.all(np.diff(drop, axis=0) >= 0)


def test_low_exposure_zone_gets_less_shock(ctx, shoemaker_request):
    highest = drop_by_scenario(shoemaker_request, ctx)
    lowest = drop_by_scenario(replace(shoemaker_request, zone="trujillo_cercado"), ctx)
    assert lowest.sum() < highest.sum()


def test_shock_falls_in_rainy_season(ctx, shoemaker_request):
    drop = drop_by_scenario(shoemaker_request, ctx)[2]  # nino_fuerte, ene..dic
    assert drop[[5, 6, 7, 8]].sum() == 0  # junio a setiembre sin lluvias
    assert drop[1] > 0  # febrero


def test_surplus_includes_other_household_income(ctx, shoemaker_request):
    with_household = replace(
        shoemaker_request,
        profile=replace(shoemaker_request.profile, other_household_income=800.0),
    )
    diff = expected_surplus(with_household, ctx) - expected_surplus(shoemaker_request, ctx)
    np.testing.assert_allclose(diff, 800.0)


def test_expected_business_income(ctx, shoemaker_request):
    income = expected_business_income(shoemaker_request, ctx)
    assert income.shape == (12,)
    assert income.mean() == pytest.approx(6_000.0)


def test_net_surplus_matches_expert_example(ctx, shoemaker_request):
    """Ingresos S/ 5,000, egresos S/ 3,000 y otras cuotas S/ 300 → saldo neto S/ 1,700."""
    profile = replace(
        shoemaker_request.profile,
        strong_months=[],
        weak_months=[],
        typical_monthly_income=5_000.0,
        fixed_expenses=3_000.0,
        other_debt_payments=300.0,
    )
    req = replace(shoemaker_request, profile=profile)
    normal = expected_surplus(req, ctx)[0]
    assert normal.mean() == pytest.approx(1_700.0)


def test_other_debt_payments_lower_the_surplus(ctx, shoemaker_request):
    indebted = replace(
        shoemaker_request,
        profile=replace(shoemaker_request.profile, other_debt_payments=400.0),
    )
    diff = expected_surplus(shoemaker_request, ctx) - expected_surplus(indebted, ctx)
    np.testing.assert_allclose(diff, 400.0)
