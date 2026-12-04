import numpy as np
import pytest

from app.domain.metrics import (
    balances,
    client_total_cost,
    fixed_installment,
    lender_pv,
    monthly_interest,
    monthly_rate,
    p_late,
    payment_pressure,
)

# Caso calculado a mano: S/ 15 000, TEA 35 %, 12 meses.
#   r = 1.35^(1/12) − 1 = 0.0253241
#   cuota = 15 000 · r / (1 − 1.35⁻¹) = 1465.18
AMOUNT, ANNUAL_RATE, TERM = 15_000.0, 0.35, 12


@pytest.mark.parametrize(
    ("installments", "surplus", "expected"),
    [
        ([100, 100], [[200, 0]], 0.0),  # El ahorro previo cubre el mes flojo.
        ([100, 100], [[0, 200]], 1.0),  # El ingreso futuro no evita el atraso previo.
        ([0, 100], [[-50, 100]], 1.0),  # El déficit de la gracia se arrastra.
        ([0, 100], [[-50, 150]], 0.0),  # La cuota posterior cubre también el déficit.
        ([0, 0], [[-50, -50]], 0.0),  # Sin cuota exigible nunca hay atraso.
        ([0], [[-1e-9]], 0.0),
        ([1e-9], [[0]], 0.0),  # El umbral es estricto.
        ([5e-10], [[0]], 0.0),  # Se tolera el redondeo.
        ([2e-9], [[0]], 1.0),
    ],
)
def test_p_late_uses_accumulated_household_cash(installments, surplus, expected):
    assert p_late(installments, np.array(surplus)) == expected


def test_p_late_returns_one_probability_per_scenario():
    surplus = np.array([[[200, 0], [0, 200], [100, 100]], [[0, 200], [100, 0], [200, 0]]])
    result = p_late([100, 100], surplus)
    assert result.shape == (2,)
    np.testing.assert_allclose(result, [1 / 3, 2 / 3])


@pytest.mark.parametrize(
    ("installments", "surplus", "expected"),
    [
        ([100, 100], [[200, 0]], 1.0),  # El ahorro del primer mes no cubre el segundo.
        ([100, 100], [[200, 100]], 0.0),  # Cada cuota cabe en el excedente de su mes.
        ([0, 100], [[-50, 100]], 0.0),  # Sin cuota exigible no hay presión.
        ([0, 0], [[-50, -50]], 0.0),
        ([1e-9], [[0]], 0.0),  # El umbral es estricto.
        ([5e-10], [[0]], 0.0),  # Se tolera el redondeo.
        ([2e-9], [[0]], 1.0),
    ],
)
def test_payment_pressure_compares_each_installment_with_its_own_month(
    installments, surplus, expected
):
    assert payment_pressure(installments, np.array(surplus)) == expected


def test_payment_pressure_returns_one_probability_per_scenario():
    surplus = np.array([[[200, 0], [0, 200], [100, 100]], [[0, 200], [100, 0], [200, 0]]])
    result = payment_pressure([100, 100], surplus)
    assert result.shape == (2,)
    np.testing.assert_allclose(result, [2 / 3, 1.0])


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


def test_recovery_month_fixed_hand_calculated():
    from app.domain.metrics import recovery_month

    # VP a 5 meses ≈ S/ 6 801; a 6 meses ≈ S/ 8 062: supera S/ 7 500 en el sexto.
    fixed = [fixed_installment(AMOUNT, ANNUAL_RATE, TERM)] * TERM
    assert lender_pv(fixed[:5], ANNUAL_RATE) < 7_500
    assert lender_pv(fixed[:6], ANNUAL_RATE) >= 7_500
    assert recovery_month(fixed, ANNUAL_RATE, AMOUNT) == 6
    early = np.array(fixed)
    early[0] += 3_000
    early[-1] -= 3_000
    recovered = recovery_month(early, ANNUAL_RATE, AMOUNT)
    assert recovered is not None
    assert recovered < 6


@pytest.mark.parametrize("installments", [[], [0, 0], [100, 100]])
def test_recovery_month_never_reached(installments):
    from app.domain.metrics import recovery_month

    assert recovery_month(installments, ANNUAL_RATE, AMOUNT) is None


def test_recovery_month_exact_threshold_and_custom_share():
    from app.domain.metrics import recovery_month

    assert recovery_month([25, 25, 50], 0, 100) == 2
    assert recovery_month([25, 25, 50], 0, 100, share=1) == 3
