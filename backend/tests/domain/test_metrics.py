import numpy as np
import pytest

from app.domain.metrics import (
    balances,
    client_total_cost,
    fixed_installment,
    lender_pv,
    monthly_interest,
    monthly_rate,
)

# Caso calculado a mano: S/ 15 000, TEA 35 %, 12 meses.
#   r = 1.35^(1/12) − 1 = 0.0253241
#   cuota = 15 000 · r / (1 − 1.35⁻¹) = 1465.18
AMOUNT, ANNUAL_RATE, TERM = 15_000.0, 0.35, 12


def test_monthly_rate_matches_annual_rate():
    assert monthly_rate(ANNUAL_RATE) == pytest.approx(0.0253241, abs=1e-7)
    assert (1 + monthly_rate(ANNUAL_RATE)) ** 12 == pytest.approx(1 + ANNUAL_RATE)


def test_fixed_installment_hand_calculated():
    assert fixed_installment(AMOUNT, ANNUAL_RATE, TERM) == pytest.approx(1465.18, abs=0.01)


def test_fixed_installment_zero_rate():
    assert fixed_installment(1_200.0, 0.0, 12) == pytest.approx(100.0)


@pytest.mark.parametrize(("amount", "term"), [(0.0, 12), (-1.0, 12), (1_000.0, 0)])
def test_fixed_installment_rejects_invalid_inputs(amount, term):
    with pytest.raises(ValueError):
        fixed_installment(amount, ANNUAL_RATE, term)


def test_fixed_pv_at_rate_is_amount():
    installments = [fixed_installment(AMOUNT, ANNUAL_RATE, TERM)] * TERM
    assert lender_pv(installments, ANNUAL_RATE) == pytest.approx(AMOUNT, abs=1e-6)


def test_pv_drops_if_paid_later():
    fixed_amount = fixed_installment(AMOUNT, ANNUAL_RATE, TERM)
    early = np.full(TERM, fixed_amount)
    late = early.copy()
    late[0] -= 500.0
    late[-1] += 500.0
    assert lender_pv(late, ANNUAL_RATE) < lender_pv(early, ANNUAL_RATE)


def test_client_total_cost():
    fixed_amount = fixed_installment(AMOUNT, ANNUAL_RATE, TERM)
    assert client_total_cost([fixed_amount] * TERM) == pytest.approx(17_582.13, abs=0.01)


def test_fixed_balances_end_at_zero():
    fixed_amount = fixed_installment(AMOUNT, ANNUAL_RATE, TERM)
    s = balances(AMOUNT, ANNUAL_RATE, [fixed_amount] * TERM)
    assert s[0] == AMOUNT
    # saldo final tras la última cuota
    assert s[-1] * (1 + monthly_rate(ANNUAL_RATE)) - fixed_amount == pytest.approx(0.0, abs=1e-6)


def test_monthly_interest():
    assert monthly_interest(AMOUNT, ANNUAL_RATE) == pytest.approx(AMOUNT * 0.0253241, abs=0.01)
