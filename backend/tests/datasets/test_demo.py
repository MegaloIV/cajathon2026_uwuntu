import numpy as np

from app.datasets.demo import _annuity, demo_context, demo_portfolio


def test_demo_portfolio_is_reproducible():
    assert demo_portfolio(20, seed=1) == demo_portfolio(20, seed=1)
    assert demo_portfolio(20, seed=1) != demo_portfolio(20, seed=2)


def test_demo_portfolio_fits_the_context_and_the_payment_rule():
    ctx = demo_context()
    for loan in demo_portfolio():
        assert loan.zone in ctx.zone_exposure
        assert loan.business_type in ctx.seasonality
        pr = loan.profile
        net = (
            pr.typical_monthly_income
            + pr.other_household_income
            - pr.fixed_expenses
            - pr.other_debt_payments
        )
        # cuota ≤ 40 % del saldo neto (regla del experto), con margen por redondeo
        assert _annuity(loan.amount, loan.annual_rate, loan.term_months) <= 0.40 * net + 1


def test_demo_portfolio_follows_a_real_catalog():
    seasonality = {"bakery": np.ones(12), "hardware_store": np.linspace(0.8, 1.2, 12)}
    loans = demo_portfolio(60, seasonality=seasonality, zone_weights={"a": 9.0, "b": 1.0})
    assert {loan.business_type for loan in loans} <= set(seasonality)
    in_a = sum(loan.zone == "a" for loan in loans)
    assert in_a > 40  # la zona con más peso concentra la cartera
