"""Cobranza prioritaria por zona y mes."""

from dataclasses import replace
from datetime import date

import pytest

from app.domain.collection import loan_ref, prioritize_collection, zone_month_risk
from app.domain.contract import ClientProfile
from app.domain.planning import plan_zones


def _loan(base, income: float, amount: float = 6_000, zone: str = "el_porvenir"):
    return replace(
        base,
        zone=zone,
        amount=amount,
        term_months=12,
        start_month=date(2027, 1, 1),
        profile=ClientProfile(
            strong_months=[],
            weak_months=[],
            no_income_months=[],
            typical_monthly_income=income,
            fixed_expenses=1_000,
            other_household_income=0,
        ),
    )


def test_only_loans_of_the_zone_with_installment_in_the_month(ctx, parameters, shoemaker_request):
    inside = _loan(shoemaker_request, 5_000)
    other_zone = _loan(shoemaker_request, 5_000, zone="la_esperanza")
    finished = replace(inside, start_month=date(2025, 1, 1))
    items = prioritize_collection(
        [inside, other_zone, finished], "el_porvenir", date(2027, 3, 1), "inactive", ctx, parameters
    )
    assert [i.loan_ref for i in items] == [loan_ref(inside)]
    item = items[0]
    assert item.business_type == inside.business_type
    assert 0 < item.balance < inside.amount
    assert item.installment > 0
    assert 0 <= item.p_shortfall <= 1


def test_tight_loans_come_first(ctx, parameters, shoemaker_request):
    loose = _loan(shoemaker_request, 20_000)
    tight = _loan(shoemaker_request, 1_400)
    medium = _loan(shoemaker_request, 1_900)
    # Julio: sin riesgo climático, nada de plan B.
    items = prioritize_collection(
        [loose, medium, tight], "el_porvenir", date(2027, 7, 1), "inactive", ctx, parameters
    )
    assert [i.loan_ref for i in items] == [loan_ref(tight), loan_ref(medium), loan_ref(loose)]
    assert [i.action for i in items] == ["visit", "visit", "call_before_due"]
    pressures = [i.payment_pressure for i in items]
    assert pressures == sorted(pressures, reverse=True)


def test_plan_b_only_in_risky_months(ctx, parameters, shoemaker_request):
    tight = _loan(shoemaker_request, 1_900, amount=9_000)
    rainy = prioritize_collection(
        [tight], "el_porvenir", date(2027, 3, 1), "alert", ctx, parameters
    )
    dry = prioritize_collection([tight], "el_porvenir", date(2027, 7, 1), "alert", ctx, parameters)
    assert zone_month_risk("el_porvenir", date(2027, 3, 1), "alert", ctx) >= 0.3
    assert rainy[0].action == "offer_plan_b"
    assert "si el cliente acepta" in rainy[0].reason
    assert dry[0].action != "offer_plan_b"


def test_zone_risk_matches_planning(ctx, parameters):
    rows = plan_zones([], "watch", ctx, parameters, date(2027, 2, 1), 1)
    for row in rows:
        assert zone_month_risk(row.zone, date(2027, 2, 1), "watch", ctx) == pytest.approx(row.risk)


def test_refs_are_anonymous_stable_and_unique(ctx, parameters, shoemaker_request):
    loan = _loan(shoemaker_request, 5_000)
    items = prioritize_collection(
        [loan, loan], "el_porvenir", date(2027, 2, 1), "inactive", ctx, parameters
    )
    refs = [i.loan_ref for i in items]
    assert refs[0] == loan_ref(loan)
    assert refs[0].startswith("CR-")
    assert len(set(refs)) == 2


def test_unknown_zone_raises(ctx, parameters):
    with pytest.raises(ValueError, match="Zona"):
        prioritize_collection([], "atlantida", date(2027, 1, 1), "inactive", ctx, parameters)
