"""Cobranza prioritaria por zona y mes."""

from dataclasses import replace
from datetime import date

import pytest

from app.domain.collection import (
    loan_ref,
    prioritize_collection,
    stable_loan_ids,
    zone_month_risk,
)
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
    (inside_id, _, _) = stable_loan_ids([inside, other_zone, finished])
    assert [i.loan_id for i in items] == [inside_id]
    assert [i.loan_ref for i in items] == [loan_ref(inside_id)]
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
    loose_id, medium_id, tight_id = stable_loan_ids([loose, medium, tight])
    assert [i.loan_id for i in items] == [tight_id, medium_id, loose_id]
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
    ids = stable_loan_ids([loan, loan])
    assert sorted(i.loan_id for i in items) == sorted(ids)
    assert len(set(ids)) == 2  # dos créditos idénticos: ids distintos
    assert stable_loan_ids([loan, loan]) == ids  # y los mismos en cada arranque
    refs = [i.loan_ref for i in items]
    assert all(r.startswith("CR-") for r in refs)
    assert len(set(refs)) == 2


def test_real_ids_pass_through(ctx, parameters, shoemaker_request):
    tight = _loan(shoemaker_request, 1_400)
    loose = _loan(shoemaker_request, 20_000)
    other_zone = _loan(shoemaker_request, 5_000, zone="la_esperanza")
    ids = [
        "791232d5-f02c-5962-960d-fd697a6ae9e3",
        "edcb3164-13f2-5df5-adf3-883f4e688af3",
        "00000000-0000-0000-0000-000000000003",
    ]
    items = prioritize_collection(
        [loose, other_zone, tight],
        "el_porvenir",
        date(2027, 7, 1),
        "inactive",
        ctx,
        parameters,
        loan_ids=[ids[0], ids[2], ids[1]],
    )
    assert [(i.loan_id, i.loan_ref) for i in items] == [
        (ids[1], "CR-EDCB3164"),
        (ids[0], "CR-791232D5"),
    ]


def test_loan_ids_must_match_the_portfolio(ctx, parameters, shoemaker_request):
    loan = _loan(shoemaker_request, 5_000)
    with pytest.raises(ValueError, match="loan_ids"):
        prioritize_collection(
            [loan, loan],
            "el_porvenir",
            date(2027, 2, 1),
            "inactive",
            ctx,
            parameters,
            loan_ids=["a"],
        )


def test_unknown_zone_raises(ctx, parameters):
    with pytest.raises(ValueError, match="Zona"):
        prioritize_collection([], "atlantida", date(2027, 1, 1), "inactive", ctx, parameters)
