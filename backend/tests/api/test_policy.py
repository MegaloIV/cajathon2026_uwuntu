"""Umbrales de negocio (POLICY_*): se cambian por variable de entorno sin tocar código.

Los valores por defecto son supuestos sin validar con la Caja (docs/supuestos-a-validar.md);
estos tests comprueban que la API usa los de la configuración y no unos fijos en el código.
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_evaluation_store
from app.main import create_app
from tests.api.conftest import offline_settings
from tests.api.test_evaluations import LOW_RISK_ZONE, MemoryStore

PLANNING = "/api/v1/planning/zones"
COLLECTION = "/api/v1/planning/collection"

type ClientFactory = Callable[..., TestClient]


@pytest.fixture
def client_with(monkeypatch) -> Iterator[ClientFactory]:
    """Cliente de la API con las variables POLICY_* que se le pasen (sin `.env`)."""
    opened: list[TestClient] = []

    def make(store: MemoryStore | None = None, **env: str) -> TestClient:
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        app = create_app(offline_settings())
        if store is not None:
            app.dependency_overrides[get_evaluation_store] = lambda: store
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def _low_risk_summary(client: TestClient, payload: dict[str, object]) -> dict[str, Any]:
    response = client.post("/api/v1/schedules", json={**payload, "zone": LOW_RISK_ZONE})
    assert response.status_code == 200, response.text
    return response.json()["summary"]


def test_env_thresholds_change_the_advisor_light(client_with, valid_payload):
    # Zona de bajo riesgo: P(atraso) de unos pocos puntos, verde con los umbrales de siempre.
    assert _low_risk_summary(client_with(), valid_payload)["light"] == "green"
    strict = client_with(POLICY_AMBER_P_LATE="0.001", POLICY_RED_P_LATE="0.002")
    summary = _low_risk_summary(strict, valid_payload)
    assert summary["light"] == "red"
    assert summary["decision"] == "refer_to_committee"


def test_env_thresholds_change_each_schedule_light(client_with, valid_payload):
    body = {**valid_payload, "zone": LOW_RISK_ZONE}
    default = client_with().post("/api/v1/schedules", json=body).json()["schedules"]
    assert {s["light"] for s in default} == {"green"}
    strict = client_with(POLICY_AMBER_P_LATE="0.001", POLICY_RED_P_LATE="0.002")
    schedules = strict.post("/api/v1/schedules", json=body).json()["schedules"]
    assert [s["kind"] for s in schedules] == [s["kind"] for s in default]
    assert all(s["light"] == "red" for s in schedules if s["p_late_weighted"] >= 0.002)


def test_evaluation_list_light_uses_the_configured_thresholds(client_with, valid_payload):
    store = MemoryStore()
    default = client_with(store)
    _low_risk_summary(default, valid_payload)
    [item] = default.get("/api/v1/evaluations").json()["items"]
    assert 0 < item["p_late_weighted"] < 0.15
    assert item["light"] == "green"

    strict = client_with(store, POLICY_AMBER_P_LATE="0.001", POLICY_RED_P_LATE="0.5")
    [item] = strict.get("/api/v1/evaluations").json()["items"]
    assert item["light"] == "amber"


def _campaign_rows(client: TestClient) -> list[dict[str, Any]]:
    rows = client.get(PLANNING, params={"start": "2027-01", "months": 12}).json()["rows"]
    return [r for r in rows if r["campaign"] is not None]


def test_env_campaign_thresholds_change_the_lending_target(client_with):
    wide = {"POLICY_CAMPAIGN_MIN_SHARE": "0.01"}  # más zonas cuentan como de campaña
    default_rows = _campaign_rows(client_with(**wide))
    assert any(r["lending_target_factor"] < 0.95 for r in default_rows)

    raised = _campaign_rows(
        client_with(**wide, POLICY_CAMPAIGN_FLOOR="0.95", POLICY_VERY_HIGH_RISK="0.99")
    )
    assert len(raised) == len(default_rows) > 0
    assert all(r["lending_target_factor"] >= 0.95 for r in raised)


def test_env_collection_cuts_change_the_suggested_action(client_with):
    params = {"zone_id": "el_porvenir", "month": "2027-03", "limit": 500}
    default = client_with().get(COLLECTION, params=params).json()["loans"]
    assert any(loan["action"] == "call_before_due" for loan in default)

    eager = client_with(POLICY_VISIT_PRESSURE="0.001", POLICY_VISIT_SHORTFALL="0.001")
    loans = eager.get(COLLECTION, params=params).json()["loans"]
    assert len(loans) == len(default)
    assert {loan["action"] for loan in loans} <= {"offer_plan_b", "visit"}
