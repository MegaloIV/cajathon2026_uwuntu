"""Historial de evaluaciones: `GET /evaluations` y `GET /evaluations/{id}` con propiedad.

Asesor: solo las suyas. Gerente: todas. Gerente regional: solo las de su región. Las ajenas
responden 404. Con una base en memoria (siempre) y contra un Postgres desechable con
`--db-url`.
"""

from collections.abc import Iterator
from typing import ClassVar
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api.auth import Authenticator
from app.api.deps import get_evaluation_store
from app.api.evaluations import OLD_CONTRACT
from app.db.evaluations import NewEvaluation
from app.db.profiles import Profile
from app.main import create_app
from tests.api.conftest import offline_settings
from tests.api.test_auth import (
    _KEY,
    ANALYST,
    MANAGER,
    OTHER_ANALYST,
    SUPABASE_URL,
    _settings,
    bearer,
)
from tests.api.test_evaluations import (
    HIGH_RISK_ZONE,
    LOW_RISK_ZONE,
    MemoryStore,
    _db_client,
    pg_url,  # noqa: F401  # fixture de Postgres compartida
)

REGIONAL = uuid4()
NORTH = "La Libertad"
OTHER_REGION = "Lima"  # en los tests, LOW_RISK_ZONE pasa a esta región
REGIONS = {HIGH_RISK_ZONE: NORTH, LOW_RISK_ZONE: OTHER_REGION}
PROFILES: dict[UUID, Profile] = {
    ANALYST: Profile("asesor"),
    OTHER_ANALYST: Profile("asesor"),
    MANAGER: Profile("gerente"),
    REGIONAL: Profile("gerente", NORTH),
}


class HistoryStore(MemoryStore):
    """`MemoryStore` con LOW_RISK_ZONE en otra región."""

    regions: ClassVar[dict[str, str]] = {**MemoryStore.regions, **REGIONS}
    profiles: ClassVar[dict[UUID, tuple[str, str | None]]] = {
        ANALYST: ("Ana Torres", "Agencia Centro")  # OTHER_ANALYST: perfil sin nombre
    }


@pytest.fixture
def store() -> HistoryStore:
    return HistoryStore()


@pytest.fixture
def client(store) -> Iterator[TestClient]:
    app = create_app(_settings())
    app.dependency_overrides[get_evaluation_store] = lambda: store
    with TestClient(app) as c:
        app.state.auth = Authenticator(
            SUPABASE_URL, roles=PROFILES.get, signing_key=lambda _t: _KEY.public_key()
        )
        yield c


def _evaluate(client: TestClient, user: UUID, payload: dict, zone: str = HIGH_RISK_ZONE) -> str:
    response = client.post(
        "/api/v1/schedules", json={**payload, "zone": zone}, headers=bearer(user)
    )
    assert response.status_code == 200
    return response.json()["evaluation_id"]


def _listed(client: TestClient, user: UUID, **params: str) -> list[str]:
    response = client.get("/api/v1/evaluations", params=params, headers=bearer(user))
    assert response.status_code == 200
    return [item["id"] for item in response.json()["items"]]


@pytest.fixture
def evaluations(client, valid_payload) -> dict[str, str]:
    """Una evaluación de cada asesor en la región del gerente regional y una fuera de ella."""
    return {
        "own": _evaluate(client, ANALYST, valid_payload),
        "own_other_region": _evaluate(client, ANALYST, valid_payload, LOW_RISK_ZONE),
        "other": _evaluate(client, OTHER_ANALYST, valid_payload),
    }


def test_advisor_lists_only_own_evaluations_newest_first(client, evaluations):
    assert _listed(client, ANALYST) == [evaluations["own_other_region"], evaluations["own"]]
    assert _listed(client, OTHER_ANALYST) == [evaluations["other"]]


def test_manager_lists_all_evaluations(client, evaluations):
    assert set(_listed(client, MANAGER)) == set(evaluations.values())


def test_regional_manager_lists_only_own_region(client, evaluations):
    response = client.get("/api/v1/evaluations", headers=bearer(REGIONAL))
    assert {i["id"] for i in response.json()["items"]} == {
        evaluations["own"],
        evaluations["other"],
    }
    assert response.json()["region"] == NORTH


def test_list_summary_has_recommended_schedule_and_plan_b(client, evaluations, valid_payload):
    items = client.get("/api/v1/evaluations", headers=bearer(ANALYST)).json()["items"]
    by_id = {i["id"]: i for i in items}
    with_offer = by_id[evaluations["own"]]
    without_offer = by_id[evaluations["own_other_region"]]
    assert with_offer["recommended_kind"] == "seasonal_plan_b"
    assert without_offer["recommended_kind"] == "seasonal"
    assert with_offer["plan_b_status"] == "not_offered"
    assert with_offer["amount"] == valid_payload["amount"]
    assert with_offer["term_months"] == valid_payload["term_months"]
    assert 0 <= with_offer["p_late_weighted"] <= 1
    assert with_offer["advisor_id"] == str(ANALYST)


def test_manager_sees_the_advisor_name_or_null_without_profile_name(client, evaluations):
    items = client.get("/api/v1/evaluations", headers=bearer(MANAGER)).json()["items"]
    by_id = {i["id"]: i for i in items}
    assert (
        by_id[evaluations["own"]]["advisor_name"],
        by_id[evaluations["own"]]["advisor_agency"],
    ) == (
        "Ana Torres",
        "Agencia Centro",
    )
    assert by_id[evaluations["other"]]["advisor_name"] is None
    assert by_id[evaluations["other"]]["advisor_id"] == str(OTHER_ANALYST)
    detail = client.get(f"/api/v1/evaluations/{evaluations['own']}", headers=bearer(MANAGER))
    assert detail.json()["summary"]["advisor_name"] == "Ana Torres"


def test_manager_filters_by_advisor(client, evaluations):
    assert set(_listed(client, MANAGER, advisor_id=str(ANALYST))) == {
        evaluations["own"],
        evaluations["own_other_region"],
    }
    assert _listed(client, REGIONAL, advisor_id=str(ANALYST)) == [evaluations["own"]]
    assert _listed(client, MANAGER, advisor_id=str(uuid4())) == []


def test_advisor_filter_does_not_open_other_advisors_evaluations(client, evaluations):
    assert _listed(client, OTHER_ANALYST, advisor_id=str(ANALYST)) == [evaluations["other"]]


def test_advisors_for_the_filter_are_manager_only_and_scoped(client, evaluations):
    everyone = client.get("/api/v1/evaluations/advisors", headers=bearer(MANAGER)).json()
    assert everyone["region"] is None
    assert [(a["id"], a["name"], a["agency"], a["evaluations"]) for a in everyone["advisors"]] == [
        (str(ANALYST), "Ana Torres", "Agencia Centro", 2),
        (str(OTHER_ANALYST), None, None, 1),
    ]
    regional = client.get("/api/v1/evaluations/advisors", headers=bearer(REGIONAL)).json()
    assert regional["region"] == NORTH
    assert {a["id"]: a["evaluations"] for a in regional["advisors"]} == {
        str(ANALYST): 1,
        str(OTHER_ANALYST): 1,
    }
    forbidden = client.get("/api/v1/evaluations/advisors", headers=bearer(ANALYST))
    assert forbidden.status_code == 403


def test_list_filters_by_zone_and_business_type(client, evaluations):
    assert _listed(client, MANAGER, zone_id=LOW_RISK_ZONE) == [evaluations["own_other_region"]]
    assert _listed(client, MANAGER, business_type_id="agriculture") == []


def test_list_paginates(client, evaluations):
    first = client.get("/api/v1/evaluations", params={"limit": 2}, headers=bearer(MANAGER)).json()
    second = client.get(
        "/api/v1/evaluations", params={"limit": 2, "offset": 2}, headers=bearer(MANAGER)
    ).json()
    assert (len(first["items"]), first["next_offset"]) == (2, 2)
    assert (len(second["items"]), second["next_offset"]) == (1, None)
    assert {i["id"] for i in first["items"] + second["items"]} == set(evaluations.values())


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"zone_id": "El Porvenir"},
        {"advisor_id": "ana"},
    ],
)
def test_list_rejects_bad_parameters(client, params):
    response = client.get("/api/v1/evaluations", params=params, headers=bearer(MANAGER))
    assert response.status_code == 422


def test_detail_returns_the_saved_request_and_response(client, store, evaluations):
    evaluation_id = evaluations["own"]
    response = client.get(f"/api/v1/evaluations/{evaluation_id}", headers=bearer(ANALYST))
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["id"] == evaluation_id
    assert data["response"] == store.saved[UUID(evaluation_id)].response
    assert data["request"]["zone"] == HIGH_RISK_ZONE
    assert data["notices"] == []


@pytest.mark.parametrize(
    ("user", "key", "visible"),
    [
        (ANALYST, "own", True),
        (ANALYST, "other", False),
        (OTHER_ANALYST, "own", False),
        (MANAGER, "own_other_region", True),
        (REGIONAL, "other", True),
        (REGIONAL, "own_other_region", False),
    ],
)
def test_detail_and_plan_b_of_others_return_404(client, evaluations, user, key, visible):
    evaluation_id = evaluations[key]
    detail = client.get(f"/api/v1/evaluations/{evaluation_id}", headers=bearer(user))
    plan_b = client.get(f"/api/v1/evaluations/{evaluation_id}/plan-b", headers=bearer(user))
    expected = 200 if visible else 404
    assert (detail.status_code, plan_b.status_code) == (expected, expected)


def test_unknown_evaluation_returns_404(client):
    response = client.get(f"/api/v1/evaluations/{uuid4()}", headers=bearer(MANAGER))
    assert response.status_code == 404


def test_detail_saved_with_an_old_contract_keeps_the_summary(client, store, evaluations):
    saved = store.saved[UUID(evaluations["own"])]
    store.saved[saved.id] = NewEvaluation(
        **{
            **saved.__dict__,
            "request": {**saved.request, "campo_viejo": 1},
            "response": {
                **saved.response,
                "schedules": [{**s} for s in saved.response["schedules"]],
            },
        }
    )
    del store.saved[saved.id].response["schedules"][0]["installments"]
    data = client.get(f"/api/v1/evaluations/{saved.id}", headers=bearer(ANALYST)).json()
    assert (data["request"], data["response"]) == (None, None)
    assert data["notices"] == [OLD_CONTRACT]
    assert data["summary"]["id"] == str(saved.id)


def test_history_without_database_returns_503():
    with TestClient(create_app(offline_settings())) as c:
        assert c.get("/api/v1/evaluations").status_code == 503
        assert c.get(f"/api/v1/evaluations/{uuid4()}").status_code == 503
        assert c.get("/api/v1/evaluations/advisors").status_code == 503


# ---------------------------------------------------------------------------------
# De punta a punta contra un Postgres desechable (--db-url)
# ---------------------------------------------------------------------------------


def test_history_end_to_end_with_postgres(pg_url, valid_payload):  # noqa: F811
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(
            "insert into public.business_types (id, name, bcrp_sector) "
            "values ('footwear', 'Calzado', 'manufacturing')"
        )
        conn.execute(
            "insert into public.zones (id, name, province, region) "
            "values ('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad')"
        )
    with _db_client(pg_url) as c:
        evaluation_id = c.post("/api/v1/schedules", json=valid_payload).json()["evaluation_id"]
        listed = c.get("/api/v1/evaluations").json()
        detail = c.get(f"/api/v1/evaluations/{evaluation_id}").json()
    assert [i["id"] for i in listed["items"]] == [evaluation_id]
    summary = listed["items"][0]
    assert (summary["zone_name"], summary["region"]) == ("El Porvenir", "La Libertad")
    assert detail["response"]["evaluation_id"] == evaluation_id
    assert detail["request"]["amount"] == valid_payload["amount"]
    assert detail["notices"] == []
    assert (summary["advisor_name"], summary["advisor_agency"]) == (None, None)  # sin asesor
