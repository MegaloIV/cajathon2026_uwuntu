"""La API con un catálogo procesado (no el de demostración)."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.datasets.test_context import _catalog


def test_api_serves_and_uses_the_processed_catalog(tmp_path):
    _catalog(tmp_path)
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=None,
        offline_mode=True,
        data_dir=tmp_path,
        auth_required=False,
    )
    with TestClient(create_app(settings)) as client:
        types = client.get("/api/v1/catalogs/business-types").json()
        zones = client.get("/api/v1/catalogs/zones").json()
        geo = client.get("/api/v1/exposure").json()
        payload = {
            "business_type": "bakery",
            "zone": "huanchaco",
            "amount": 8000,
            "term_months": 12,
            "annual_rate": 0.35,
            "start_month": "2027-01",
            "profile": {
                "strong_months": [12],
                "weak_months": [6],
                "no_income_months": [],
                "typical_monthly_income": 5000,
                "fixed_expenses": 2000,
                "other_household_income": 0,
            },
        }
        schedules = client.post("/api/v1/schedules", json=payload)

    assert {t["id"] for t in types} == {"footwear", "bakery"}
    assert {z["id"] for z in zones} == {"el_porvenir", "huanchaco"}
    assert len(geo["features"]) == 2
    assert abs(sum(f["properties"]["pct_portfolio_exposed"] for f in geo["features"]) - 0.3) < 0.01
    assert schedules.status_code == 200
    assert any("Supuestos" in n for n in schedules.json()["notices"])
