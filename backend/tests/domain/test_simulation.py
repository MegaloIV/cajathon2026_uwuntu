from dataclasses import replace

import numpy as np

from app.domain.cash_flow import expected_surplus
from app.domain.simulation import SIGMA_MONTH, SIGMA_YEAR, simulate_surplus


def test_shape(ctx, parameters, shoemaker_request):
    exc = simulate_surplus(shoemaker_request, ctx, parameters)
    assert exc.shape == (4, parameters.n_paths, 12)


def test_same_seed_same_result(ctx, parameters, shoemaker_request):
    a = simulate_surplus(shoemaker_request, ctx, parameters)
    b = simulate_surplus(shoemaker_request, ctx, parameters)
    np.testing.assert_array_equal(a, b)


def test_other_seed_other_result(ctx, parameters, shoemaker_request):
    a = simulate_surplus(shoemaker_request, ctx, parameters)
    b = simulate_surplus(shoemaker_request, ctx, replace(parameters, seed=7))
    assert not np.array_equal(a, b)


def test_mean_converges_to_expected_cash_flow(ctx, parameters, shoemaker_request):
    p = replace(parameters, n_paths=20_000)
    mean = simulate_surplus(shoemaker_request, ctx, p).mean(axis=1)
    expected = expected_surplus(shoemaker_request, ctx)
    income = shoemaker_request.profile.typical_monthly_income
    np.testing.assert_allclose(mean, expected, atol=0.02 * income)


def test_nino_gives_less_surplus_than_normal(ctx, parameters, shoemaker_request):
    exc = simulate_surplus(shoemaker_request, ctx, parameters)
    assert exc[3].mean() < exc[0].mean()


def test_without_income_volatility_uses_the_default_constants(ctx, parameters, shoemaker_request):
    explicit = replace(ctx, income_volatility={"footwear": (SIGMA_MONTH, SIGMA_YEAR)})
    np.testing.assert_array_equal(
        simulate_surplus(shoemaker_request, ctx, parameters),
        simulate_surplus(shoemaker_request, explicit, parameters),
    )


def test_income_volatility_of_another_business_type_changes_nothing(
    ctx, parameters, shoemaker_request
):
    other = replace(ctx, income_volatility={"agriculture": (0.5, 0.4)})
    np.testing.assert_array_equal(
        simulate_surplus(shoemaker_request, ctx, parameters),
        simulate_surplus(shoemaker_request, other, parameters),
    )


def test_higher_income_volatility_raises_the_surplus_dispersion(ctx, parameters, shoemaker_request):
    base = simulate_surplus(shoemaker_request, ctx, parameters)[0]
    wide = simulate_surplus(
        shoemaker_request, replace(ctx, income_volatility={"footwear": (0.40, 0.20)}), parameters
    )[0]
    narrow = simulate_surplus(
        shoemaker_request, replace(ctx, income_volatility={"footwear": (0.05, 0.02)}), parameters
    )[0]
    assert narrow.std() < base.std() < wide.std()
