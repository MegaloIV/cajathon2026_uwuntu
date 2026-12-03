def test_portfolio_plan_b_reduces_late_payments(client):
    data = client.post("/api/v1/portfolio/simulation", json={"scenario": "strong_nino"}).json()
    late = {r["kind"]: r["pct_late"] for r in data["results"]}
    assert late["seasonal_plan_b"] < late["seasonal"] < late["fixed"]


def test_planning_by_zone_and_month(client):
    data = client.get("/api/v1/planning/zones", params={"start": "2027-01", "months": 6}).json()
    assert data["start"] == "2027-01"
    assert len(data["rows"]) == 6 * 4
    assert {f["month"] for f in data["rows"]} == {f"2027-0{m}" for m in range(1, 7)}


def test_planning_exposed_zone_lowers_target_in_rains(client):
    rows = client.get(
        "/api/v1/planning/zones",
        params={"start": "2027-01", "months": 12, "zone": "el_porvenir"},
    ).json()["rows"]
    target = {f["month"]: f["lending_target_factor"] for f in rows}
    assert target["2027-02"] < target["2027-07"]


def test_planning_unknown_zone_returns_404(client):
    assert client.get("/api/v1/planning/zones", params={"zone": "atlantida"}).status_code == 404


def test_planning_crosses_year_boundary(client):
    rows = client.get(
        "/api/v1/planning/zones",
        params={"start": "2026-11", "months": 3, "zone": "el_porvenir"},
    ).json()["rows"]
    assert [f["month"] for f in rows] == ["2026-11", "2026-12", "2027-01"]


def test_exposure_is_valid_geojson(client):
    data = client.get("/api/v1/exposure").json()
    assert data["type"] == "FeatureCollection"
    lon, lat = data["features"][0]["geometry"]["coordinates"]
    assert -82 < lon < -68
    assert -19 < lat < 0


def test_portfolio_uses_engine_on_demo_portfolio(client):
    data = client.post("/api/v1/portfolio/simulation", json={"scenario": "normal"}).json()
    assert data["n_clients"] == 150
    assert [r["kind"] for r in data["results"]] == ["fixed", "seasonal", "seasonal_plan_b"]
    fixed, seasonal, _ = data["results"]
    assert fixed["refinancings_avoided"] == 0  # es la base de comparación
    assert seasonal["total_lender_pv"] >= fixed["total_lender_pv"] - 1
    assert any("Cartera de demostración" in n for n in data["notices"])


def test_portfolio_filters_by_zone(client):
    all_clients = client.post("/api/v1/portfolio/simulation", json={}).json()["n_clients"]
    one_zone = client.post("/api/v1/portfolio/simulation", json={"zones": ["el_porvenir"]}).json()[
        "n_clients"
    ]
    assert 0 < one_zone < all_clients


def test_portfolio_unknown_zone_returns_422(client):
    response = client.post("/api/v1/portfolio/simulation", json={"zones": ["atlantida"]})
    assert response.status_code == 422
    assert "atlantida" in response.json()["detail"]


def test_planning_alert_raises_risk(client):
    params = {"start": "2027-02", "months": 1, "zone": "el_porvenir"}
    watch = client.get("/api/v1/planning/zones", params=params).json()["rows"][0]
    client.put("/api/v1/enfen/status", json={"status": "alert"})
    alert = client.get("/api/v1/planning/zones", params=params).json()["rows"][0]
    assert alert["risk"] > watch["risk"]
    assert alert["exposed_portfolio"] > 0
