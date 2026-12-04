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
        grace = set(sched.grace_period.months) if sched.grace_period else set()
        outside_grace = np.array([m not in grace for m, _, _ in sched.installments])
        assert np.all(installments[outside_grace] >= c_min - 1e-9)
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


def test_seasonal_keeps_as_much_savings_as_fixed(ctx, parameters, shoemaker_request):
    res = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    fixed, st = res.schedules[0], res.schedules[1]
    # Con la caja acumulada, el estacional ya no cobra de más al inicio de la campaña (antes
    # quedaba en 0.030 frente al 0.004 del fijo).
    assert fixed.p_late["normal"] == pytest.approx(0.004)
    assert st.p_late["normal"] <= fixed.p_late["normal"]


def test_over_capacity_does_not_load_the_first_strong_month(ctx, parameters, shoemaker_request):
    # Crédito que supera la capacidad, empezando en el mes fuerte: la primera cuota no puede
    # ser la más alta ni pasar de lo que entra en promedio ese mes.
    profile = replace(shoemaker_request.profile, typical_monthly_income=3_000.0)
    req = replace(shoemaker_request, profile=profile)
    fixed, st, _ = generate_schedules(req, "alert", ctx, parameters).schedules
    first = st.installments[0][1]
    assert first <= max(c for _, c, _ in st.installments[1:])
    assert first < 2 * fixed.installments[0][1]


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


@pytest.mark.parametrize("alpha", [0.60, 0.40])
def test_rules_hold_with_expert_capacity_cap(ctx, parameters, shoemaker_request, alpha):
    """El experto pide cuota ≤ 30–40 % del saldo neto: las garantías se cumplen igual."""
    p = replace(parameters, surplus_alpha=alpha)
    for business_type, zone in itertools.product(SEASONALITY, ZONE_EXPOSURE):
        req = replace(shoemaker_request, business_type=business_type, zone=zone)
        _check_rules(generate_schedules(req, "alert", ctx, p), req, p)


def test_over_capacity_notice_suggests_max_amount(ctx, parameters, shoemaker_request):
    profile = replace(shoemaker_request.profile, typical_monthly_income=4_000.0)
    req = replace(shoemaker_request, profile=profile)
    res = generate_schedules(req, "inactive", ctx, replace(parameters, surplus_alpha=0.40))
    notice = " ".join(res.notices)
    assert "monto máximo recomendable" in notice
    max_amount = float(notice.split("S/ ")[1].split(".")[0].replace(",", ""))
    assert 0 < max_amount < req.amount


def test_max_affordable_amount_fits_without_notices(ctx, parameters, shoemaker_request):
    from app.domain.optimizer import max_affordable_amount
    from app.domain.simulation import simulate_surplus

    p = replace(parameters, surplus_alpha=0.40)
    profile = replace(shoemaker_request.profile, typical_monthly_income=4_000.0)
    req = replace(shoemaker_request, profile=profile)
    normal = simulate_surplus(req, ctx, p)[0]
    fixed = np.full(12, fixed_installment(req.amount, req.annual_rate, 12))
    max_amount = max_affordable_amount(fixed, req.annual_rate, normal, np.ones(12, bool), p)
    fits = replace(req, amount=0.95 * max_amount)
    res = generate_schedules(fits, "inactive", ctx, p)
    assert not any("monto máximo" in n for n in res.notices)
