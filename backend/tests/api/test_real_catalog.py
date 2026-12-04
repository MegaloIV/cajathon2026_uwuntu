"""La API con un catálogo procesado (no el de demostración)."""

import pandas as pd
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.api.conftest import offline_settings
from tests.datasets.test_context import _catalog


def write_zone_activity(data_dir):
    """Tablas de actividad principal para las dos zonas del catálogo de prueba."""
    season = [0.8, 0.8, 0.9, 1.2, 1.4, 1.2, 1.0, 0.9, 0.9, 1.0, 1.0, 0.9]
    zones = ("el_porvenir", "huanchaco")
    summary = [
        {
            "zone": zone,
            "main_business_type": "agriculture",
            "main_share": 0.6,
            "main_sector": "agriculture",
            "top3": "[]",
            "hhi": 0.4,
            "identified_companies": 100,
            "reliable": True,
        }
        for zone in zones
    ]
    monthly = [
        {"zone": z, "month": m + 1, "factor": f} for z in zones for m, f in enumerate(season)
    ]
    folder = data_dir / "processed"
    pd.DataFrame(summary).to_parquet(folder / "zone_main_activity.parquet")
    pd.DataFrame(monthly).to_parquet(folder / "zone_activity_seasonality.parquet")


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


def test_app_context_carries_the_zone_season(tmp_path):
    _catalog(tmp_path)
    write_zone_activity(tmp_path)
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=None,
        offline_mode=True,
        data_dir=tmp_path,
        auth_required=False,
    )
    app = create_app(settings)
    with TestClient(app):
        season = app.state.context.zone_season
        assert set(season) == {"el_porvenir", "huanchaco"}
        assert season["huanchaco"].main_sector == "agriculture"
        assert season["huanchaco"].seasonality.shape == (12,)


def test_app_context_has_no_zone_season_with_demo_data():
    app = create_app(offline_settings())
    with TestClient(app):
        assert app.state.context.zone_season == {}
