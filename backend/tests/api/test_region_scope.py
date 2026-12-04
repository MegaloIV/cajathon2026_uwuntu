"""Gerente regional (`perfiles.region`): planificación, cartera y exposición de su región.

El catálogo de demostración tiene todas las zonas en La Libertad: aquí una pasa a otra
región para ver que el gerente regional no la ve y el gerente de negocios sí.
"""

from collections.abc import Iterator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.api.auth import CurrentUser, current_user
from app.api.region import region_zones
from app.main import create_app
from tests.api.conftest import offline_settings

NORTH = "La Libertad"
MOVED_ZONE = "trujillo_cercado"  # en estos tests, de la región "Lima"
NORTH_MANAGER = CurrentUser(id=None, role="gerente", region=NORTH)
LIMA_MANAGER = CurrentUser(id=None, role="gerente", region="Lima")
BUSINESS_MANAGER = CurrentUser(id=None, role="gerente", region=None)


@pytest.fixture
def app_and_client() -> Iterator[tuple[object, TestClient]]:
    app = create_app(offline_settings())
    with TestClient(app) as c:
        catalog = app.state.catalog
        app.state.catalog = replace(
            catalog,
            zones=tuple(
                replace(z, region="Lima") if z.id == MOVED_ZONE else z for z in catalog.zones
            ),
        )
        yield app, c


def _as(app_and_client, user: CurrentUser) -> TestClient:
    app, c = app_and_client
    app.dependency_overrides[current_user] = lambda: user
    return c


def test_region_zones_is_none_without_region(app_and_client):
    app, _ = app_and_client
    assert region_zones(app.state.catalog, BUSINESS_MANAGER) is None
    assert region_zones(app.state.catalog, LIMA_MANAGER) == {MOVED_ZONE}


def test_planning_shows_only_the_managers_region(app_and_client):
    params = {"start": "2027-01", "months": 2}
    everyone = _as(app_and_client, BUSINESS_MANAGER).get("/api/v1/planning/zones", params=params)
    north = _as(app_and_client, NORTH_MANAGER).get("/api/v1/planning/zones", params=params)
    all_zones = {r["zone"] for r in everyone.json()["rows"]}
    north_zones = {r["zone"] for r in north.json()["rows"]}
    assert MOVED_ZONE in all_zones
    assert north_zones == all_zones - {MOVED_ZONE}
    assert any(NORTH in n for n in north.json()["notices"])
    assert not any("tu región" in n for n in everyone.json()["notices"])


def test_planning_zone_of_another_region_returns_404(app_and_client):
    c = _as(app_and_client, NORTH_MANAGER)
    assert c.get("/api/v1/planning/zones", params={"zone": MOVED_ZONE}).status_code == 404
    assert c.get("/api/v1/planning/zones", params={"zone": "el_porvenir"}).status_code == 200


def test_portfolio_counts_only_the_managers_region(app_and_client):
    body = {"scenario": "normal"}
    everyone = _as(app_and_client, BUSINESS_MANAGER).post("/api/v1/portfolio/simulation", json=body)
    lima = _as(app_and_client, LIMA_MANAGER).post("/api/v1/portfolio/simulation", json=body)
    only_moved = _as(app_and_client, BUSINESS_MANAGER).post(
        "/api/v1/portfolio/simulation", json={**body, "zones": [MOVED_ZONE]}
    )
    assert lima.json()["n_clients"] == only_moved.json()["n_clients"]
    assert 0 < lima.json()["n_clients"] < everyone.json()["n_clients"]
    assert any("Lima" in n for n in lima.json()["notices"])


def test_portfolio_ignores_zones_outside_the_region(app_and_client):
    c = _as(app_and_client, LIMA_MANAGER)
    response = c.post(
        "/api/v1/portfolio/simulation", json={"scenario": "normal", "zones": ["el_porvenir"]}
    )
    assert response.status_code == 200
    assert response.json()["n_clients"] == 0


def test_exposure_shows_only_the_managers_region(app_and_client):
    everyone = _as(app_and_client, BUSINESS_MANAGER).get("/api/v1/exposure").json()
    lima = _as(app_and_client, LIMA_MANAGER).get("/api/v1/exposure").json()
    assert MOVED_ZONE in {f["properties"]["zone"] for f in everyone["features"]}
    assert [f["properties"]["zone"] for f in lima["features"]] == [MOVED_ZONE]
    # El % se calcula sobre la cartera de la región: con una sola zona, es su exposición.
    only = lima["features"][0]["properties"]
    assert only["pct_portfolio_exposed"] == pytest.approx(only["exposure"], abs=1e-4)
