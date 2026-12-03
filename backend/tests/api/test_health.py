def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_exposes_all_contract_endpoints(client):
    routes = set(client.get("/openapi.json").json()["paths"])
    assert {
        "/api/v1/enfen/status",
        "/api/v1/scenarios",
        "/api/v1/catalogs/business-types",
        "/api/v1/catalogs/zones",
        "/api/v1/profile",
        "/api/v1/schedules",
        "/api/v1/schedules/explanation",
        "/api/v1/schedules/committee-report",
        "/api/v1/portfolio/simulation",
        "/api/v1/planning/zones",
        "/api/v1/exposure",
    } <= routes


def test_cors_allows_frontend_origin(client):
    response = client.options(
        "/api/v1/catalogs/business-types",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_other_origin(client):
    response = client.options(
        "/api/v1/catalogs/business-types",
        headers={"Origin": "https://otro.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers
