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
