"""Solicitudes de reprogramación: nueva evaluación, estados, alcance y contrato nuevo.

Con una base en memoria (siempre) y contra un Postgres desechable con `--db-url`.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import get_args
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api.auth import CurrentUser, current_user
from app.api.deps import get_restructuring_store
from app.api.restructuring import NO_DATABASE
from app.config import Settings
from app.datasets.context import load_data
from app.db import restructuring as db
from app.db.restructuring import (
    Contract,
    NewRestructuringRequest,
    RestructuringChange,
    RestructuringNotFoundError,
    StoredRestructuringRequest,
    next_status,
)
from app.main import create_app
from app.schemas import restructuring as schemas
from tests.api.conftest import NO_DATA_DIR, offline_settings

BASE = "/api/v1/restructuring"
ADVISOR = CurrentUser(id=uuid4(), role="asesor")
OTHER_ADVISOR = CurrentUser(id=uuid4(), role="asesor")
MANAGER = CurrentUser(id=uuid4(), role="gerente")
NORTH = "La Libertad"
ZONE = "el_porvenir"  # de La Libertad
LIMA_ZONE = "trujillo_cercado"  # en estos tests, de la región "Lima" (como en la base)
NORTH_MANAGER = CurrentUser(id=uuid4(), role="gerente", region=NORTH)
LIMA_MANAGER = CurrentUser(id=uuid4(), role="gerente", region="Lima")
# asesor → (nombre, agencia), como el left join con `perfiles` (OTHER_ADVISOR no tiene nombre)
ADVISOR_PROFILES = {ADVISOR.id: ("Ana Torres", "Agencia Centro")}
# zona → (nombre, región), como el left join con `zones` en la base
ZONES = {
    z.id: (z.name, "Lima" if z.id == LIMA_ZONE else z.region) for z in load_data(NO_DATA_DIR).zones
}


class MemoryStore:
    """Solicitudes en memoria con las mismas transiciones y alcance que la base."""

    def __init__(self) -> None:
        self.rows: dict[UUID, StoredRestructuringRequest] = {}

    def create(self, r: NewRestructuringRequest) -> StoredRestructuringRequest:
        zone_name, zone_region = ZONES.get(r.zone_id or "", (None, None))
        advisor_name, advisor_agency = (
            ADVISOR_PROFILES.get(r.advisor_id, (None, None)) if r.advisor_id else (None, None)
        )
        self.rows[r.id] = StoredRestructuringRequest(
            id=r.id,
            advisor_id=r.advisor_id,
            created_at=datetime.now(tz=UTC),
            request=r.request,
            chosen_option=r.chosen_option,
            client_requested=r.client_requested,
            overindebtedness_checked=r.overindebtedness_checked,
            status="requested",
            contract_number=None,
            contract=None,
            zone_id=r.zone_id,
            zone_name=zone_name,
            zone_region=zone_region,
            advisor_name=advisor_name,
            advisor_agency=advisor_agency,
            history=[
                RestructuringChange(None, "requested", r.advisor_id, r.note, datetime.now(tz=UTC))
            ],
        )
        return self.rows[r.id]

    def get(self, request_id: UUID) -> StoredRestructuringRequest:
        if request_id not in self.rows:
            raise RestructuringNotFoundError(str(request_id))
        return self.rows[request_id]

    def recent(
        self, advisor_id: UUID | None, limit: int, region: str | None = None
    ) -> list[StoredRestructuringRequest]:
        rows = [
            r
            for r in self.rows.values()
            if (advisor_id is None or r.advisor_id == advisor_id)
            and (region is None or r.zone_region == region)
        ]
        return sorted(rows, key=lambda r: r.created_at, reverse=True)[:limit]

    def change(
        self,
        request_id: UUID,
        action: db.RestructuringAction,
        note: str | None,
        changed_by: UUID | None = None,
        contract: Contract | None = None,
    ) -> StoredRestructuringRequest:
        row = self.get(request_id)
        target = next_status(row.status, action)
        change = RestructuringChange(row.status, target, changed_by, note, datetime.now(tz=UTC))
        confirmed = target == "confirmed"
        assert not confirmed or contract is not None
        self.rows[request_id] = StoredRestructuringRequest(
            **{
                **row.__dict__,
                "status": target,
                "history": [*row.history, change],
                "overindebtedness_checked": row.overindebtedness_checked or confirmed,
                "contract_number": contract.number if contract else None,
                "contract": contract.body if contract else None,
            }
        )
        return self.rows[request_id]


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


def _client(store: object, user: CurrentUser | None = None) -> TestClient:
    app = create_app(offline_settings())
    app.dependency_overrides[get_restructuring_store] = lambda: store
    if user is not None:
        app.dependency_overrides[current_user] = lambda: user
    return TestClient(app)


@pytest.fixture
def store_client(store) -> Iterator[TestClient]:
    with _client(store) as c:
        yield c


@pytest.fixture
def evaluation() -> dict[str, object]:
    return {
        "outstanding_principal": 8000,
        "total_debt": 9000,
        "annual_rate": 0.35,
        "refinance_term_months": 24,
        "start_month": "2027-03",
        "grace_months": 2,
        "grace_kind": "partial",
        "profile": {
            "strong_months": [12],
            "weak_months": [2],
            "typical_monthly_income": 4000,
            "fixed_expenses": 2200,
            "other_household_income": 300,
            "other_debt_payments": 400,
        },
    }


def _body(evaluation: dict, **changes) -> dict:
    body = {
        "client_requested": True,
        "zone_id": ZONE,
        "evaluation": evaluation,
        "chosen_kind": "reschedule",
    }
    return {**body, **changes}


def _create(client: TestClient, evaluation: dict, **changes) -> dict:
    body = _body(evaluation)
    response = client.post(f"{BASE}/requests", json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def _act(client: TestClient, request_id: str, action: str, **extra):
    return client.post(f"{BASE}/requests/{request_id}/status", json={"action": action, **extra})


def test_schema_literals_match_db_literals():
    assert get_args(schemas.RestructuringStatus) == get_args(db.RestructuringStatus)
    assert get_args(schemas.RestructuringAction) == get_args(db.RestructuringAction)


# ---------------------------------------------------------------------------------
# Nueva evaluación: la cuota sale del flujo de caja
# ---------------------------------------------------------------------------------


def test_evaluation_computes_affordable_installment_from_cash_flow(client, evaluation):
    response = client.post(f"{BASE}/evaluation", json=evaluation)
    assert response.status_code == 200
    data = response.json()
    capacity = data["capacity"]
    assert capacity["household_balance"] == 300 - 2200 - 400
    assert capacity["net_surplus"] == pytest.approx(
        capacity["business_income"] + capacity["household_balance"], abs=0.01
    )
    assert capacity["affordable_installment"] == pytest.approx(
        capacity["surplus_alpha"] * capacity["net_surplus"], abs=0.01
    )
    reschedule = data["options"][0]
    assert reschedule["kind"] == "reschedule"
    assert reschedule["regular_installment"] == pytest.approx(
        capacity["affordable_installment"], abs=0.01
    )


def test_more_other_debts_lower_the_affordable_installment(client, evaluation):
    before = client.post(f"{BASE}/evaluation", json=evaluation).json()["capacity"]
    evaluation["profile"]["other_debt_payments"] = 800
    after = client.post(f"{BASE}/evaluation", json=evaluation).json()["capacity"]
    assert after["affordable_installment"] < before["affordable_installment"]


def test_evaluation_reuses_profile_validations(client, evaluation):
    evaluation["profile"]["weak_months"] = [12]  # también es fuerte
    assert client.post(f"{BASE}/evaluation", json=evaluation).status_code == 422


def test_evaluation_works_without_database(client, evaluation):
    assert client.post(f"{BASE}/evaluation", json=evaluation).status_code == 200


# ---------------------------------------------------------------------------------
# Solicitudes
# ---------------------------------------------------------------------------------


def test_requests_without_database_return_503(client, evaluation):
    responses = [
        client.post(f"{BASE}/requests", json=_body(evaluation)),
        client.get(f"{BASE}/requests"),
        client.get(f"{BASE}/requests/{uuid4()}"),
        client.post(f"{BASE}/requests/{uuid4()}/status", json={"action": "offer"}),
    ]
    for response in responses:
        assert response.status_code == 503
        assert response.json()["detail"] == NO_DATABASE


@pytest.mark.parametrize("client_requested", [False, None, "true", 1])
def test_client_requested_is_mandatory(store_client, store, evaluation, client_requested):
    body = _body(evaluation)
    del body["client_requested"]
    if client_requested is not None:
        body["client_requested"] = client_requested
    response = store_client.post(f"{BASE}/requests", json=body)
    assert response.status_code == 422
    assert store.rows == {}


def test_create_stores_evaluation_and_chosen_option(store_client, store, evaluation):
    data = _create(store_client, evaluation, chosen_kind="refinance", note="Pidió en agencia")
    assert data["status"] == "requested"
    assert data["kind"] == "refinance"
    assert data["chosen_option"]["term_months"] == 24
    assert data["allowed_actions"] == ["offer"]
    assert data["contract"] is None
    assert data["evaluation"]["profile"]["other_debt_payments"] == 400
    assert [(h["from_status"], h["to_status"]) for h in data["history"]] == [(None, "requested")]
    stored = store.rows[UUID(data["id"])]
    assert stored.client_requested is True
    assert stored.zone_id == ZONE
    assert {o["kind"] for o in stored.request["options"]} == {"reschedule", "refinance"}
    assert (data["zone_id"], data["zone_name"], data["region"]) == (ZONE, "El Porvenir", NORTH)


@pytest.mark.parametrize("zone_id", [None, "", "zona_que_no_existe", "El Porvenir"])
def test_zone_is_mandatory_and_must_exist(store_client, store, evaluation, zone_id):
    body = _body(evaluation)
    if zone_id is None:
        del body["zone_id"]
    else:
        body["zone_id"] = zone_id
    response = store_client.post(f"{BASE}/requests", json=body)
    assert response.status_code == 422
    assert store.rows == {}


def test_unavailable_option_returns_422(store_client, store, evaluation):
    evaluation["profile"]["fixed_expenses"] = 5000  # saldo neto negativo: no puede pagar
    response = store_client.post(f"{BASE}/requests", json=_body(evaluation))
    assert response.status_code == 422
    assert "no aplica reprogramación" in response.json()["detail"]
    assert store.rows == {}


def test_full_flow_confirms_and_issues_new_contract(store_client, evaluation):
    request_id = _create(store_client, evaluation)["id"]
    assert _act(store_client, request_id, "offer").json()["allowed_actions"] == [
        "accept",
        "reject",
    ]
    accepted = _act(store_client, request_id, "accept").json()
    assert accepted["over_indebtedness_reminder"] is not None
    assert accepted["allowed_actions"] == ["confirm"]
    confirmed = _act(store_client, request_id, "confirm", overindebtedness_checked=True)
    assert confirmed.status_code == 200
    data = confirmed.json()
    assert data["status"] == "confirmed"
    assert data["overindebtedness_checked"] is True
    assert data["allowed_actions"] == []
    contract = data["contract"]
    assert contract["contract_number"].startswith("RP-")
    assert data["contract_number"] == contract["contract_number"]
    assert contract["amount"] == 8000
    assert contract["annual_rate"] == 0.35
    assert contract["regular_installment"] == data["chosen_option"]["regular_installment"]
    assert contract["first_month"] == "2027-03"
    assert contract["term_months"] == len(contract["installments"])
    assert contract["contract_number"] in contract["text"]
    assert [h["to_status"] for h in data["history"]] == [
        "requested",
        "offered",
        "accepted",
        "confirmed",
    ]


def test_client_can_reject(store_client, evaluation):
    request_id = _create(store_client, evaluation)["id"]
    _act(store_client, request_id, "offer")
    rejected = _act(store_client, request_id, "reject", note="Prefiere pagar como está").json()
    assert rejected["status"] == "rejected"
    assert rejected["allowed_actions"] == []
    assert rejected["history"][-1]["note"] == "Prefiere pagar como está"
    confirm = _act(store_client, request_id, "confirm", overindebtedness_checked=True)
    assert confirm.status_code == 409


@pytest.mark.parametrize(
    ("previous", "action"),
    [
        ([], "accept"),
        ([], "reject"),
        ([], "confirm"),
        (["offer"], "offer"),
        (["offer"], "confirm"),
        (["offer", "accept"], "reject"),
        (["offer", "accept"], "offer"),
        (["offer", "reject"], "accept"),
    ],
)
def test_invalid_transition_returns_409(store_client, evaluation, previous, action):
    request_id = _create(store_client, evaluation)["id"]
    for step in previous:
        assert _act(store_client, request_id, step).status_code == 200
    response = _act(store_client, request_id, action, overindebtedness_checked=True)
    assert response.status_code == 409
    assert "No se puede" in response.json()["detail"]


def test_confirm_requires_overindebtedness_check(store_client, store, evaluation):
    request_id = _create(store_client, evaluation)["id"]
    for step in ("offer", "accept"):
        _act(store_client, request_id, step)
    for extra in ({}, {"overindebtedness_checked": False}):
        response = _act(store_client, request_id, "confirm", **extra)
        assert response.status_code == 422
    assert store.rows[UUID(request_id)].status == "accepted"


def test_unknown_request_returns_404(store_client):
    assert store_client.get(f"{BASE}/requests/{uuid4()}").status_code == 404
    assert _act(store_client, str(uuid4()), "offer").status_code == 404


def test_other_advisors_request_returns_404(store, evaluation):
    with _client(store, ADVISOR) as mine:
        request_id = _create(mine, evaluation)["id"]
    with _client(store, OTHER_ADVISOR) as other:
        assert other.get(f"{BASE}/requests/{request_id}").status_code == 404
        assert _act(other, request_id, "offer").status_code == 404
        assert other.get(f"{BASE}/requests").json()["requests"] == []
    assert store.rows[UUID(request_id)].status == "requested"


def test_manager_sees_and_moves_every_request(store, evaluation):
    with _client(store, ADVISOR) as mine:
        request_id = _create(mine, evaluation)["id"]
        assert [r["id"] for r in mine.get(f"{BASE}/requests").json()["requests"]] == [request_id]
    with _client(store, MANAGER) as manager:
        assert manager.get(f"{BASE}/requests/{request_id}").status_code == 200
        offered = _act(manager, request_id, "offer").json()
        listed = manager.get(f"{BASE}/requests").json()["requests"]
    assert offered["history"][-1]["changed_by"] == str(MANAGER.id)
    assert [r["id"] for r in listed] == [request_id]
    assert listed[0]["status"] == "offered"


def test_manager_sees_the_advisor_name_or_null_without_profile_name(store, evaluation):
    with _client(store, ADVISOR) as mine:
        named = _create(mine, evaluation)
    with _client(store, OTHER_ADVISOR) as other:
        unnamed = _create(other, evaluation)["id"]
    assert (named["advisor_name"], named["advisor_agency"]) == ("Ana Torres", "Agencia Centro")
    with _client(store, MANAGER) as manager:
        listed = {r["id"]: r for r in manager.get(f"{BASE}/requests").json()["requests"]}
        detail = manager.get(f"{BASE}/requests/{named['id']}").json()
    assert listed[named["id"]]["advisor_name"] == "Ana Torres"
    assert (listed[unnamed]["advisor_name"], listed[unnamed]["advisor_agency"]) == (None, None)
    assert listed[unnamed]["advisor_id"] == str(OTHER_ADVISOR.id)
    assert detail["advisor_name"] == "Ana Torres"
    assert detail["advisor_agency"] == "Agencia Centro"


def test_regional_manager_sees_only_requests_of_their_region(store, evaluation):
    with _client(store, ADVISOR) as mine:
        north_id = _create(mine, evaluation)["id"]
        lima_id = _create(mine, evaluation, zone_id=LIMA_ZONE)["id"]
    with _client(store, NORTH_MANAGER) as north:
        assert north.get(f"{BASE}/requests/{north_id}").status_code == 200
        assert north.get(f"{BASE}/requests/{lima_id}").status_code == 404
        assert _act(north, lima_id, "offer").status_code == 404
        assert _act(north, north_id, "offer").status_code == 200
        listed = north.get(f"{BASE}/requests").json()
    assert [r["id"] for r in listed["requests"]] == [north_id]
    assert listed["region"] == NORTH
    assert store.rows[UUID(lima_id)].status == "requested"
    with _client(store, LIMA_MANAGER) as lima:
        assert lima.get(f"{BASE}/requests/{lima_id}").json()["zone_name"] == "Trujillo (cercado)"
        assert [r["id"] for r in lima.get(f"{BASE}/requests").json()["requests"]] == [lima_id]
    with _client(store, MANAGER) as manager:
        listed = manager.get(f"{BASE}/requests").json()
    assert {r["id"] for r in listed["requests"]} == {north_id, lima_id}
    assert listed["region"] is None


def test_regional_manager_does_not_see_requests_without_zone(store, evaluation):
    """Las solicitudes anteriores a la zona: solo su asesor y el gerente de negocios."""
    with _client(store, ADVISOR) as mine:
        request_id = _create(mine, evaluation)["id"]
    old = store.rows[UUID(request_id)]
    store.rows[old.id] = StoredRestructuringRequest(
        **{**old.__dict__, "zone_id": None, "zone_name": None, "zone_region": None}
    )
    with _client(store, NORTH_MANAGER) as north:
        assert north.get(f"{BASE}/requests/{request_id}").status_code == 404
        assert north.get(f"{BASE}/requests").json()["requests"] == []
    with _client(store, MANAGER) as manager:
        assert manager.get(f"{BASE}/requests/{request_id}").json()["zone_id"] is None
    with _client(store, ADVISOR) as mine:
        assert mine.get(f"{BASE}/requests/{request_id}").status_code == 200


def test_list_is_most_recent_first_and_limited(store_client, evaluation):
    ids = [_create(store_client, evaluation)["id"] for _ in range(3)]
    listed = store_client.get(f"{BASE}/requests", params={"limit": 2}).json()["requests"]
    assert [r["id"] for r in listed] == ids[::-1][:2]
    assert store_client.get(f"{BASE}/requests", params={"limit": 0}).status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"action": "revert"},
        {"action": "offer", "note": "x" * 501},
        {"action": "offer", "extra": 1},
    ],
)
def test_rejects_malformed_actions(store_client, evaluation, body):
    request_id = _create(store_client, evaluation)["id"]
    response = store_client.post(f"{BASE}/requests/{request_id}/status", json=body)
    assert response.status_code == 422


# ---------------------------------------------------------------------------------
# Contra Postgres (--db-url)
# ---------------------------------------------------------------------------------


@pytest.fixture
def pg_url(request: pytest.FixtureRequest) -> str:
    url = request.config.getoption("--db-url")
    if not url:
        pytest.skip("sin --db-url: tests contra Postgres desactivados")
    if "supabase" in url:
        pytest.fail("--db-url apunta a Supabase: los tests vacían tablas, usar un Postgres local")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("truncate public.restructuring_requests restart identity cascade")
        conn.execute(
            "insert into public.zones (id, name, province, region) values "
            "('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad') on conflict (id) do nothing"
        )
    return url


def test_end_to_end_with_postgres(pg_url, evaluation):
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=pg_url,
        offline_mode=False,
        data_dir=NO_DATA_DIR,
        auth_required=False,
    )
    with TestClient(create_app(settings)) as c:
        request_id = _create(c, evaluation, chosen_kind="refinance")["id"]
        for action in ("offer", "accept"):
            assert _act(c, request_id, action).status_code == 200
        confirmed = _act(c, request_id, "confirm", overindebtedness_checked=True).json()
        assert _act(c, request_id, "confirm", overindebtedness_checked=True).status_code == 409
        detail = c.get(f"{BASE}/requests/{request_id}").json()
        listed = c.get(f"{BASE}/requests").json()["requests"]

    assert confirmed["status"] == "confirmed"
    assert confirmed["contract"]["contract_number"].startswith("RF-")
    assert confirmed["contract"]["amount"] == 9000
    assert detail == confirmed
    assert (detail["zone_id"], detail["zone_name"], detail["region"]) == (
        ZONE,
        "El Porvenir",
        NORTH,
    )
    assert [r["id"] for r in listed] == [request_id]
    assert detail["advisor_name"] is None  # AUTH_REQUIRED=false: sin asesor ni perfil
    with psycopg.connect(pg_url) as conn:
        row = conn.execute(
            "select status, overindebtedness_checked, contract_number, confirmed_at is not null, "
            "zone_id from public.restructuring_requests"
        ).fetchone()
    assert row == ("confirmed", True, confirmed["contract_number"], True, ZONE)


def test_zone_missing_in_supabase_returns_422_with_postgres(pg_url, evaluation):
    """La zona está en el catálogo de la API pero no en `zones` de Supabase."""
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=pg_url,
        offline_mode=False,
        data_dir=NO_DATA_DIR,
        auth_required=False,
    )
    with TestClient(create_app(settings)) as c:
        response = c.post(f"{BASE}/requests", json=_body(evaluation, zone_id="la_esperanza"))
    assert response.status_code == 422
    assert "catálogo de Supabase" in response.json()["detail"]
