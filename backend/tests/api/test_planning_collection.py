"""Campañas y meta en soles en `/planning/zones`, y cobranza prioritaria."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.api.test_auth import ANALYST, MANAGER, _authenticator, _settings, bearer

ACTION_RANK = {"offer_plan_b": 0, "visit": 1, "call_before_due": 2}


def test_planning_rows_have_campaign_reason_and_soles_target(client):
    rows = client.get("/api/v1/planning/zones", params={"start": "2027-01", "months": 12}).json()[
        "rows"
    ]
    assert all(r["target_reason"] for r in rows)
    campaigns = {r["campaign"] for r in rows}
    assert "Navidad" in campaigns
    for row in rows:
        if row["campaign"] is not None:
            assert row["month"][5:7] in {"02", "03", "05", "07", "12"}
        if row["base_lending_target"] is not None:
            assert row["suggested_lending_target"] == pytest.approx(
                row["base_lending_target"] * row["lending_target_factor"], abs=0.02
            )


def test_campaign_month_keeps_target_floor_unless_very_high_risk(client):
    rows = client.get("/api/v1/planning/zones", params={"start": "2027-01", "months": 12}).json()[
        "rows"
    ]
    for row in rows:
        if row["campaign"] is not None and row["risk"] < 0.7:
            assert row["lending_target_factor"] >= 0.8


def test_collection_lists_loans_in_priority_order(client):
    data = client.get(
        "/api/v1/planning/collection", params={"zone_id": "el_porvenir", "month": "2027-03"}
    ).json()
    assert data["zone"] == "el_porvenir"
    assert data["month"] == "2027-03"
    loans = data["loans"]
    assert 0 < len(loans) == data["n_loans"]
    assert set(loans[0]) == {
        "loan_id",
        "loan_ref",
        "business_type",
        "balance",
        "installment",
        "expected_surplus",
        "p_shortfall",
        "payment_pressure",
        "action",
        "reason",
    }
    keys = [(ACTION_RANK[x["action"]], -x["p_shortfall"], -x["payment_pressure"]) for x in loans]
    assert keys == sorted(keys)


def test_collection_returns_the_portfolio_ids(client):
    state = client.app.state
    ids = set(state.portfolio_ids)
    assert len(ids) == len(state.portfolio)
    params = {"zone_id": "el_porvenir", "month": "2027-03", "limit": 500}
    loans = client.get("/api/v1/planning/collection", params=params).json()["loans"]
    assert loans
    assert {x["loan_id"] for x in loans} <= ids
    assert len({x["loan_id"] for x in loans}) == len(loans)
    for x in loans:
        assert x["loan_ref"].startswith("CR-" + x["loan_id"].replace("-", "")[:8].upper())


def test_collection_uses_the_real_ids_of_a_test_portfolio(client):
    state = client.app.state
    loans = [loan for loan in state.portfolio if loan.zone == "el_porvenir"][:3]
    real_ids = [
        "791232d5-f02c-5962-960d-fd697a6ae9e3",
        "edcb3164-13f2-5df5-adf3-883f4e688af3",
        "0a1b2c3d-0000-4000-8000-000000000003",
    ]
    state.portfolio, state.portfolio_ids = loans, real_ids
    params = {"zone_id": "el_porvenir", "month": loans[0].start_month.strftime("%Y-%m")}
    data = client.get("/api/v1/planning/collection", params=params).json()
    assert data["loans"]
    by_id = {x["loan_id"]: x["loan_ref"] for x in data["loans"]}
    assert set(by_id) <= set(real_ids)
    assert real_ids[0] in by_id
    assert by_id[real_ids[0]] == "CR-791232D5"


def test_collection_limit_and_errors(client):
    params = {"zone_id": "el_porvenir", "month": "2027-03", "limit": 2}
    data = client.get("/api/v1/planning/collection", params=params).json()
    assert len(data["loans"]) == 2
    assert data["n_loans"] >= 2
    unknown = client.get("/api/v1/planning/collection", params={"zone_id": "atlantida"})
    assert unknown.status_code == 404
    assert client.get("/api/v1/planning/collection").status_code == 422


def test_collection_is_only_for_managers():
    app = create_app(_settings())
    with TestClient(app) as client:
        app.state.auth = _authenticator()  # sin red: la llave pública de prueba
        params = {"zone_id": "el_porvenir", "month": "2027-03"}
        url = "/api/v1/planning/collection"
        assert client.get(url, params=params).status_code == 401
        assert client.get(url, params=params, headers=bearer(ANALYST)).status_code == 403
        assert client.get(url, params=params, headers=bearer(MANAGER)).status_code == 200
