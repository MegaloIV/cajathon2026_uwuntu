"""Eventos esperados (`LoanRequest.income_adjustments`): bajan el ingreso de meses concretos."""

from dataclasses import replace

import numpy as np
import pytest

from app.domain.cash_flow import expected_business_income, income_adjustment
from app.domain.engine import generate_schedules


def test_without_events_the_income_is_unchanged(shoemaker_request):
    assert np.array_equal(income_adjustment(shoemaker_request), np.ones(12))


def test_event_lowers_only_its_month(shoemaker_request, ctx):
    base = expected_business_income(shoemaker_request, ctx)
    adjusted = expected_business_income(
        replace(shoemaker_request, income_adjustments=(("2027-07", 0.5),)), ctx
    )
    assert adjusted[6] == pytest.approx(base[6] * 0.5)
    assert np.allclose(np.delete(adjusted, 6), np.delete(base, 6))


def test_events_in_the_same_month_multiply(shoemaker_request):
    request = replace(shoemaker_request, income_adjustments=(("2027-03", 0.5), ("2027-03", 0.8)))
    assert income_adjustment(request)[2] == pytest.approx(0.4)


def test_months_outside_the_term_are_ignored(shoemaker_request):
    request = replace(shoemaker_request, income_adjustments=(("2026-12", 0.5), ("2028-01", 0.1)))
    assert np.array_equal(income_adjustment(request), np.ones(12))


@pytest.mark.parametrize("factor", [-0.1, float("nan"), float("inf")])
def test_invalid_factor_is_rejected(shoemaker_request, factor):
    with pytest.raises(ValueError, match="Factor de ingreso"):
        income_adjustment(replace(shoemaker_request, income_adjustments=(("2027-05", factor),)))


def test_event_of_minus_50_percent_raises_p_late_and_payment_pressure(
    shoemaker_request, ctx, parameters
):
    base = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    hit = generate_schedules(
        replace(shoemaker_request, income_adjustments=(("2027-07", 0.5),)),
        "inactive",
        ctx,
        parameters,
    )
    base_fixed, hit_fixed = base.schedules[0], hit.schedules[0]
    # La cuota fija no cambia: el riesgo sí.
    assert base_fixed.installments == hit_fixed.installments
    assert hit_fixed.p_late_weighted > base_fixed.p_late_weighted
    assert hit_fixed.p_payment_pressure_weighted >= base_fixed.p_payment_pressure_weighted
    # El estacional se adapta: en el mes del evento no cobra más que antes.
    july = 6
    assert hit.schedules[1].installments[july][1] <= base.schedules[1].installments[july][1] + 0.01
    # La garantía del motor se mantiene con eventos.
    assert hit.schedules[1].lender_pv >= hit_fixed.lender_pv - 0.01


def test_event_of_minus_100_percent_goes_with_grace(shoemaker_request, ctx, parameters):
    request = replace(shoemaker_request, income_adjustments=(("2027-07", 0.0),))
    seasonal = generate_schedules(request, "inactive", ctx, parameters).schedules[1]
    assert seasonal.grace_period is not None
    assert seasonal.grace_period.months == ["2027-07"]
