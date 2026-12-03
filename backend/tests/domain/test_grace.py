from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.contract import ClientProfile, LoanRequest
from app.domain.engine import generate_schedules
from app.domain.metrics import balances, monthly_rate


@pytest.fixture
def avocado_request() -> LoanRequest:
    """Agricultor de palta: agosto a octubre sin cosecha que vender."""
    return LoanRequest(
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


def _seasonal(res):
    return res.schedules[1]


def _amounts(sched) -> np.ndarray:
    return np.array([c for _, c, _ in sched.installments])


def test_no_grace_without_no_income_months(ctx, parameters, shoemaker_request):
    res = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    assert all(s.grace_period is None for s in res.schedules)
    assert not any(io for s in res.schedules for _, _, io in s.installments)


def test_full_grace_when_household_cannot_cover_interest(ctx, parameters, avocado_request):
    res = generate_schedules(avocado_request, "inactive", ctx, parameters)
    sched = _seasonal(res)
    assert sched.grace_period is not None
    assert sched.grace_period.kind == "full"
    assert sched.grace_period.months == ["2027-08", "2027-09", "2027-10"]
    np.testing.assert_array_equal(_amounts(sched)[7:10], 0.0)
    assert sched.lender_pv >= res.schedules[0].lender_pv - 1e-9


def test_partial_grace_pays_exactly_the_interest(ctx, parameters, avocado_request):
    profile = replace(avocado_request.profile, other_household_income=2_000.0)
    req = replace(avocado_request, profile=profile)
    res = generate_schedules(req, "inactive", ctx, parameters)
    sched = _seasonal(res)
    assert sched.grace_period is not None
    assert sched.grace_period.kind == "partial"
    amounts = _amounts(sched)
    owed = balances(req.amount, req.annual_rate, amounts) * monthly_rate(req.annual_rate)
    np.testing.assert_allclose(amounts[7:10], owed[7:10], atol=0.02)
    assert [io for _, _, io in sched.installments][7:10] == [True, True, True]
    assert sched.lender_pv >= res.schedules[0].lender_pv - 1e-9


def test_harvest_savings_cover_fixed_and_grace_schedules(ctx, parameters, avocado_request):
    res = generate_schedules(avocado_request, "inactive", ctx, parameters)
    fixed, seasonal = res.schedules[0], res.schedules[1]
    # La reserva de la cosecha cubre incluso las cuotas fijas de los meses sin ingreso.
    assert fixed.p_late["normal"] == seasonal.p_late["normal"] == 0.0


def test_fixed_schedule_never_has_grace(ctx, parameters, avocado_request):
    res = generate_schedules(avocado_request, "inactive", ctx, parameters)
    assert res.schedules[0].grace_period is None
