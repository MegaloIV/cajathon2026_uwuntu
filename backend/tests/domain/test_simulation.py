from dataclasses import replace

import numpy as np

from app.domain.cash_flow import expected_surplus
from app.domain.simulation import simulate_surplus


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
