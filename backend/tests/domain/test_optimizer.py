import itertools
import time
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.contract import ClientProfile, LoanRequest
from app.domain.engine import generate_schedules
from app.domain.metrics import fixed_installment, lender_pv
from app.domain.optimizer import minimum_installment
from tests.conftest import SEASONALITY, ZONE_EXPOSURE


def _installments(sched) -> np.ndarray:
    return np.array([c for _, c, _ in sched.installments])


def _check_rules(res, req, p):
    assert [c.kind for c in res.schedules] == [
        "fixed",
        "seasonal",
        "seasonal_plan_b",
    ]
    fixed = res.schedules[0]
    c_min = minimum_installment(_installments(fixed)[0])
    for sched in res.schedules:
        installments = _installments(sched)
        assert installments.size == req.term_months
        assert sched.lender_pv >= fixed.lender_pv - 1e-9
        assert sched.lender_pv >= req.amount - 1e-6
        assert np.all(installments >= c_min - 1e-9)
        assert sched.client_total_cost <= (1 + p.total_cost_cap) * fixed.client_total_cost + 1e-6
        assert 0 <= sched.p_late_weighted <= 1


@pytest.mark.parametrize(
    ("business_type", "zone"), list(itertools.product(SEASONALITY, ZONE_EXPOSURE))
)
@pytest.mark.parametrize("status", ["inactive", "alert"])
def test_rules_hold_for_all_business_types_and_zones(
    ctx, parameters, shoemaker_request, business_type, zone, status
):
    req = replace(shoemaker_request, business_type=business_type, zone=zone)
    res = generate_schedules(req, status, ctx, parameters)
    _check_rules(res, req, parameters)


def test_fixed_pv_is_amount(ctx, parameters, shoemaker_request):
    res = generate_schedules(shoemaker_request, "alert", ctx, parameters)
    fixed = res.schedules[0]
    assert fixed.lender_pv == pytest.approx(shoemaker_request.amount, abs=0.5)
    assert _installments(fixed)[0] == pytest.approx(
        fixed_installment(shoemaker_request.amount, shoemaker_request.annual_rate, 12), abs=0.01
    )


def test_seasonal_follows_the_season(ctx, parameters, shoemaker_request):
    res = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    st = _installments(res.schedules[1])
    # meses fuertes del zapatero (ene–mar) pagan más que los flojos (jun, ago, set)
    assert st[[0, 1, 2]].mean() > st[[5, 7, 8]].mean()


def test_seasonal_lowers_late_payments_in_normal_scenario(ctx, parameters, shoemaker_request):
    res = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    fixed, st = res.schedules[0], res.schedules[1]
    assert st.p_late["normal"] < fixed.p_late["normal"]


def test_changing_enfen_changes_probabilities(ctx, parameters, shoemaker_request):
    a = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    b = generate_schedules(shoemaker_request, "alert", ctx, parameters)
    assert b.scenarios["strong_nino"] > a.scenarios["strong_nino"]
    assert b.schedules[0].p_late_weighted > a.schedules[0].p_late_weighted


def test_tight_case_relaxes_and_notices(ctx, parameters, shoemaker_request):
    # excedente apenas por encima de la cuota fija: con ε = 0.10 no hay solución
    profile = replace(shoemaker_request.profile, typical_monthly_income=4_300.0)
    req = replace(shoemaker_request, profile=profile)
    res = generate_schedules(req, "inactive", ctx, parameters)
    assert res.notices
    _check_rules(res, req, parameters)


def test_farming_with_no_income_months(ctx, parameters):
    req = LoanRequest(
        business_type="agriculture",
        zone="la_esperanza",
        amount=10_000.0,
        term_months=12,
        annual_rate=0.30,
        start_month=date(2027, 1, 1),
        profile=ClientProfile(
            strong_months=[4, 5],
            weak_months=[],
            no_income_months=[8, 9, 10],
            typical_monthly_income=5_000.0,
            fixed_expenses=1_500.0,
            other_household_income=1_200.0,
        ),
    )
    res = generate_schedules(req, "watch", ctx, parameters)
    _check_rules(res, req, parameters)


def test_time_with_36_months(ctx, parameters, shoemaker_request):
    req = replace(shoemaker_request, term_months=36, amount=40_000.0)
    started = time.perf_counter()
    res = generate_schedules(req, "alert", ctx, parameters)
    assert time.perf_counter() - started < 5.0
    assert len(res.schedules[1].installments) == 36
    assert lender_pv(_installments(res.schedules[1]), req.annual_rate) >= req.amount - 1e-6
