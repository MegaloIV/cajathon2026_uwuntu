"""Amortización, gracia y consentimiento de las alternativas del experto."""

from datetime import date

import pytest

from app.domain.contract import ClientProfile
from app.domain.metrics import balances, fixed_installment, monthly_rate, recovery_month
from app.domain.restructuring import (
    refinance,
    repayment_capacity,
    reschedule,
    simulate_restructuring,
)

START = date(2027, 11, 1)
RATE = 0.35


def test_lower_installment_extends_term_and_cancels_balance():
    original = reschedule(10_000, RATE, 1_000, START)
    reduced = reschedule(10_000, RATE, 500, START)
    assert reduced.term_months > original.term_months
    assert reduced.regular_installment == 500
    assert all(c == 500 for _, c, _ in reduced.installments[:-1])
    assert 0 < reduced.installments[-1][1] <= 500
    amounts = [c for _, c, _ in reduced.installments]
    balance = balances(10_000, RATE, amounts)
    assert balance[-1] * (1 + monthly_rate(RATE)) - amounts[-1] == pytest.approx(0, abs=1e-9)
    assert reduced.installments[2][0] == "2028-01"
    assert reduced.grace_period is None
    assert not any(io for _, _, io in reduced.installments)


@pytest.mark.parametrize("payment", [0, -1])
def test_cannot_pay_rejected(payment):
    with pytest.raises(ValueError, match="no aplica reprogramación: el cliente no puede pagar"):
        reschedule(10_000, RATE, payment, START)


@pytest.mark.parametrize("fraction", [0.5, 1.0])
def test_payment_not_above_interest_rejected(fraction):
    with pytest.raises(ValueError, match="no cubre los intereses"):
        reschedule(10_000, RATE, 10_000 * monthly_rate(RATE) * fraction, START)


def test_term_limit_explains_minimum_payment():
    with pytest.raises(ValueError, match=r"12 meses; la cuota mínima.*S/ 976.79"):
        reschedule(10_000, RATE, 500, START, max_term_months=12)
    payment = fixed_installment(10_000, RATE, 12)
    assert reschedule(10_000, RATE, payment, START, 12).term_months == 12


def test_full_grace_capitalizes_before_fourth_month():
    result = refinance(10_000, RATE, 12, START, 3)
    amounts = [c for _, c, _ in result.installments]
    assert amounts[:3] == [0, 0, 0]
    assert not any(io for _, _, io in result.installments)
    balance = balances(10_000, RATE, amounts)
    assert balance[3] == pytest.approx(10_000 * (1 + monthly_rate(RATE)) ** 3)
    assert balance[3] > 10_000
    assert result.regular_installment == pytest.approx(fixed_installment(balance[3], RATE, 9))
    assert result.grace_period is not None
    assert result.grace_period.months == ["2027-11", "2027-12", "2028-01"]
    assert result.grace_period.kind == "full"


def test_partial_grace_pays_exact_interest_without_capitalization():
    result = refinance(10_000, RATE, 12, START, 3, "partial")
    assert [c for _, c, _ in result.installments[:3]] == [10_000 * monthly_rate(RATE)] * 3
    assert [io for _, _, io in result.installments] == [True] * 3 + [False] * 9
    assert result.regular_installment == pytest.approx(fixed_installment(10_000, RATE, 9))
    assert result.grace_period is not None
    assert result.grace_period.kind == "partial"


@pytest.mark.parametrize("grace", [-1, 4, 1.5])
def test_invalid_grace_rejected(grace):
    with pytest.raises(ValueError, match="entre 0 y 3"):
        refinance(10_000, RATE, 12, START, grace)


def test_grace_requires_remaining_amortization():
    with pytest.raises(ValueError, match="amortización"):
        refinance(10_000, RATE, 3, START, 3)


@pytest.mark.parametrize("rate", [0, 0.30, 0.35])
@pytest.mark.parametrize("kind", ["full", "partial"])
def test_pv_cost_recovery_and_notices(rate, kind):
    options = simulate_restructuring(10_000, 11_000, rate, 500, 18, START, 3, kind)
    assert [o.kind for o in options] == ["reschedule", "refinance"]
    for option, amount in zip(options, [10_000, 11_000], strict=True):
        payments = [c for _, c, _ in option.installments]
        assert option.lender_pv == pytest.approx(amount, abs=1e-7)
        assert option.client_total_cost == pytest.approx(sum(payments))
        assert option.recovery_time_months == recovery_month(payments, rate, amount)
        assert len(payments) == option.term_months
        assert balances(amount, rate, payments)[-1] * (1 + monthly_rate(rate)) - payments[
            -1
        ] == pytest.approx(0, abs=1e-8)
        assert (
            "Antes de confirmar, revisar en la central de riesgos si tomó créditos en otras "
            "entidades desde el desembolso (sobreendeudamiento)." in option.notices
        )
        assert "Se aplica solo si el cliente lo solicita y acepta." in option.notices


@pytest.mark.parametrize(
    ("payment", "reason"), [(0, "no puede pagar"), (100, "intereses"), (260, "cuota mínima")]
)
def test_simulation_returns_refinance_with_reason_when_reschedule_unavailable(payment, reason):
    options = simulate_restructuring(10_000, 11_000, RATE, payment, 18, START)
    assert len(options) == 1
    assert options[0].kind == "refinance"
    assert any(reason in notice for notice in options[0].notices)


def test_zero_rate_exact_term_and_single_payment():
    assert reschedule(1_000, 0, 100, START).term_months == 10
    result = reschedule(1_000, RATE, 2_000, START)
    assert result.term_months == 1
    assert result.installments[0][1] == pytest.approx(1_000 * (1 + monthly_rate(RATE)))
    assert refinance(1_000, 0, 10, START).grace_period is None


@pytest.mark.parametrize(
    ("amount", "rate", "term"),
    [
        (0, RATE, 12),
        (100, -0.1, 12),
        (100, RATE, 0),
        (float("nan"), RATE, 12),
        (100, float("inf"), 12),
    ],
)
def test_invalid_financial_inputs_rejected(amount, rate, term):
    with pytest.raises(ValueError):
        refinance(amount, rate, term, START)
    with pytest.raises(ValueError):
        reschedule(amount, rate, 500, START, term)


def _profile(**changes) -> ClientProfile:
    fields = {
        "strong_months": [],
        "weak_months": [],
        "no_income_months": [],
        "typical_monthly_income": 4000.0,
        "fixed_expenses": 2000.0,
        "other_household_income": 500.0,
        "other_debt_payments": 300.0,
        **changes,
    }
    return ClientProfile(**fields)


def test_capacity_comes_from_the_whole_cash_flow():
    capacity = repayment_capacity(_profile(), 0.4)
    assert capacity.business_income == pytest.approx(4000)
    assert capacity.household_balance == pytest.approx(500 - 2000 - 300)
    assert capacity.net_surplus == pytest.approx(2200)
    assert capacity.affordable_installment == pytest.approx(0.4 * 2200)


def test_months_without_income_lower_the_capacity():
    flat = repayment_capacity(_profile(), 0.4)
    cycle = repayment_capacity(_profile(no_income_months=[1, 2, 3]), 0.4)
    assert cycle.business_income == pytest.approx(4000 * 9 / 12)
    assert cycle.affordable_installment < flat.affordable_installment


def test_negative_surplus_means_no_capacity():
    capacity = repayment_capacity(_profile(fixed_expenses=6000.0), 0.4)
    assert capacity.net_surplus < 0
    assert capacity.affordable_installment == 0


@pytest.mark.parametrize("alpha", [0.0, 1.5, float("nan")])
def test_invalid_surplus_alpha_rejected(alpha):
    with pytest.raises(ValueError, match="SURPLUS_ALPHA"):
        repayment_capacity(_profile(), alpha)
