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
