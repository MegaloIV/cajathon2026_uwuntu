"""Garantías de la oferta de reserva y de su evaluación condicional."""

from dataclasses import fields, replace
from datetime import date

import numpy as np
import pytest

from app.domain.cash_flow import expected_business_income
from app.domain.contract import SCENARIOS, PlanB
from app.domain.engine import PLAN_B_NOT_OFFERED_NOTICE, generate_schedules
from app.domain.metrics import discount_factors, lender_pv, p_late, recovery_month
from app.domain.optimizer import minimum_installment, optimize_seasonal
from app.domain.plan_b import plan_b
from app.domain.simulation import simulate_surplus
from tests.conftest import SEASONALITY, ZONE_EXPOSURE


@pytest.mark.parametrize("status", ["inactive", "watch", "alert"])
def test_reserve_preserves_base_and_accepted_pv(ctx, parameters, shoemaker_request, status):
    req = shoemaker_request
    result = generate_schedules(req, status, ctx, parameters)
    fixed, seasonal, reserve = result.schedules
    offer = reserve.plan_b
    assert offer is not None
    assert offer.trigger == "Alerta del ENFEN o declaratoria de emergencia en la zona"
    assert reserve.installments == seasonal.installments
    accepted = np.array([c for _, c in offer.installments_if_accepted])
    assert lender_pv(accepted, req.annual_rate) >= fixed.lender_pv - 1e-9
    assert np.all(accepted >= minimum_installment(fixed.installments[0][1]))
    assert accepted @ discount_factors(req.annual_rate, req.term_months) >= req.amount
    assert not any("amount" in field.name for field in fields(offer))
    assert req.amount == 15_000
    assert len(accepted) == req.term_months
    assert offer.activatable_months == [f"2027-0{m}" for m in range(1, 5)] + ["2027-12"]
    for schedule in result.schedules:
        amounts = [c for _, c, _ in schedule.installments]
        assert schedule.recovery_time_months == recovery_month(amounts, req.annual_rate, req.amount)


def test_risk_uses_accepted_only_in_stressed_scenarios(ctx, parameters, shoemaker_request):
    result = generate_schedules(shoemaker_request, "alert", ctx, parameters)
    _, seasonal, reserve = result.schedules
    assert reserve.plan_b is not None
    accepted = [c for _, c in reserve.plan_b.installments_if_accepted]
    expected = p_late(accepted, simulate_surplus(shoemaker_request, ctx, parameters))
    assert reserve.p_late["normal"] == seasonal.p_late["normal"]
    for i, scenario in enumerate(SCENARIOS[1:], start=1):
        assert reserve.p_late[scenario] == expected[i]
    assert reserve.p_late_weighted == pytest.approx(
        sum(result.scenarios[sc] * reserve.p_late[sc] for sc in SCENARIOS)
    )


def test_plan_b_lowers_strong_nino_payment_pressure_for_shoemaker(
    ctx, parameters, shoemaker_request
):
    result = generate_schedules(shoemaker_request, "alert", ctx, parameters)
    _, seasonal, reserve = result.schedules
    assert reserve.p_payment_pressure["strong_nino"] < seasonal.p_payment_pressure["strong_nino"]


@pytest.mark.parametrize(
    ("zone", "start", "term"),
    [
        ("trujillo_cercado", 1, 12),
        ("el_porvenir", 6, 4),
    ],
)
def test_no_offer_without_risk(ctx, parameters, shoemaker_request, zone, start, term):
    req = replace(shoemaker_request, zone=zone, start_month=date(2027, start, 1), term_months=term)
    _, seasonal, reserve = generate_schedules(req, "alert", ctx, parameters).schedules
    assert reserve.plan_b is None
    assert reserve.installments == seasonal.installments
    assert reserve.p_late == seasonal.p_late


def test_accepted_schedule_optimizes_only_risky_months(ctx, parameters, shoemaker_request):
    req = replace(shoemaker_request, term_months=6)
    risk = np.array([0.3, 0.3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    ctx = replace(ctx, zone_monthly_risk={req.zone: risk})
    seasonal = np.array([100, 1000, 1000, 1000, 1000, 1000.0])
    fixed = np.full(6, 1000.0)
    surplus = simulate_surplus(req, ctx, parameters)
    original = surplus.copy()
    stressed = surplus[SCENARIOS.index("normal")].copy()
    stressed[:, :2] = surplus[SCENARIOS.index("strong_nino"), :, :2]
    expected = optimize_seasonal(
        fixed, req.annual_rate, stressed, expected_business_income(req, ctx) > 0, parameters
    ).installments
    offer = plan_b(req, ctx, parameters, seasonal, fixed, surplus)
    assert offer is not None
    accepted = np.array([c for _, c in offer.installments_if_accepted])
    np.testing.assert_array_equal(accepted, expected)
    assert offer.activatable_months == ["2027-01", "2027-02"]
    assert offer.minimum_installment == minimum_installment(fixed[0])
    assert offer.recovery_months == [
        month
        for (month, value), base in zip(offer.installments_if_accepted, seasonal, strict=True)
        if value - base > 0.01
    ]
    np.testing.assert_array_equal(surplus, original)
    np.testing.assert_array_equal(seasonal, [100, 1000, 1000, 1000, 1000, 1000])


def test_offer_with_risk_through_end_of_term(ctx, parameters, shoemaker_request):
    req = replace(shoemaker_request, term_months=4)
    fixed, _, reserve = generate_schedules(req, "alert", ctx, parameters).schedules
    assert reserve.plan_b is not None
    assert reserve.plan_b.activatable_months == [f"2027-0{m}" for m in range(1, 5)]
    accepted = [value for _, value in reserve.plan_b.installments_if_accepted]
    assert lender_pv(accepted, req.annual_rate) >= fixed.lender_pv - 1e-9


def test_contract_defaults_are_compatible_and_independent():
    first = PlanB("disparador", "zona", [], 100, [])
    second = PlanB("disparador", "zona", [], 100, [])
    first.installments_if_accepted.append(("2027-01", 100))
    assert second.installments_if_accepted == []


@pytest.mark.parametrize("household_income", [0, 3_000])
def test_agricultural_accepted_schedule_respects_grace(
    ctx, parameters, shoemaker_request, household_income
):
    req = replace(
        shoemaker_request,
        business_type="agriculture",
        # Este monto conserva una mejora estricta del plan B con gracia parcial y α=0.40.
        amount=18_000 if household_income else shoemaker_request.amount,
        profile=replace(
            shoemaker_request.profile,
            # Un mes sin ingreso del negocio no puede ser a la vez un mes fuerte.
            strong_months=[m for m in shoemaker_request.profile.strong_months if m not in (1, 2)],
            weak_months=[m for m in shoemaker_request.profile.weak_months if m not in (1, 2)],
            no_income_months=[1, 2],
            other_household_income=household_income,
        ),
    )
    fixed, seasonal, reserve = generate_schedules(req, "alert", ctx, parameters).schedules
    assert reserve.plan_b is not None
    assert seasonal.grace_period is not None
    grace = set(seasonal.grace_period.months)
    offer = reserve.plan_b
    assert not grace.intersection(offer.recovery_months)
    accepted = dict(offer.installments_if_accepted)
    assert lender_pv(list(accepted.values()), req.annual_rate) >= fixed.lender_pv - 1e-9
    for month, amount, _ in seasonal.installments:
        if month in grace:
            if household_income == 0:
                assert accepted[month] == 0
            else:
                assert accepted[month] == pytest.approx(amount, abs=0.01)
        else:
            assert accepted[month] >= offer.minimum_installment


@pytest.mark.parametrize("surplus_value", [0, -1000])
def test_offer_handles_nonpositive_surplus(ctx, parameters, shoemaker_request, surplus_value):
    fixed = np.full(12, 1000.0)
    offer = plan_b(
        shoemaker_request,
        ctx,
        parameters,
        fixed,
        fixed,
        np.full((len(SCENARIOS), 2, 12), surplus_value, dtype=float),
    )
    assert offer is not None
    accepted = np.array([value for _, value in offer.installments_if_accepted])
    assert (
        lender_pv(accepted, shoemaker_request.annual_rate)
        >= lender_pv(fixed, shoemaker_request.annual_rate) - 1e-9
    )
    assert np.all(accepted >= offer.minimum_installment)
    assert accepted.sum() <= (1 + parameters.total_cost_cap) * fixed.sum()


@pytest.mark.parametrize("business_type", list(SEASONALITY))
@pytest.mark.parametrize("zone", list(ZONE_EXPOSURE))
def test_offer_guarantees_for_all_businesses_and_zones(
    ctx, parameters, shoemaker_request, business_type, zone
):
    req = replace(shoemaker_request, business_type=business_type, zone=zone)
    fixed, seasonal, reserve = generate_schedules(req, "alert", ctx, parameters).schedules
    offer = reserve.plan_b
    if offer is not None:
        assert (
            reserve.p_payment_pressure["strong_nino"] < seasonal.p_payment_pressure["strong_nino"]
        )
        accepted = np.array([value for _, value in offer.installments_if_accepted])
        assert lender_pv(accepted, req.annual_rate) >= fixed.lender_pv - 1e-9
        assert lender_pv(accepted, req.annual_rate) >= req.amount
        assert np.all(accepted >= minimum_installment(fixed.installments[0][1]))
        assert accepted.sum() <= (1 + parameters.total_cost_cap) * fixed.client_total_cost


def test_no_offer_when_strong_nino_risk_is_equal(ctx, parameters, shoemaker_request):
    req = replace(
        shoemaker_request,
        profile=replace(shoemaker_request.profile, other_household_income=100_000),
    )
    result = generate_schedules(req, "alert", ctx, parameters)
    _, seasonal, reserve = result.schedules
    assert seasonal.p_payment_pressure["strong_nino"] == 0.0
    assert reserve.plan_b is None
    assert reserve == replace(seasonal, kind="seasonal_plan_b")
    assert PLAN_B_NOT_OFFERED_NOTICE in result.notices
