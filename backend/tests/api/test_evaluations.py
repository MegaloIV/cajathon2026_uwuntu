"""Guardar cada evaluación sin bloquear `POST /schedules` y flujo del plan B (regla 5).

Con una base en memoria (siempre) y contra un Postgres desechable con `--db-url`.
"""

import asyncio
import json
import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import ClassVar, get_args
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Message

from app.api.deps import get_evaluation_store
from app.api.evaluations import NO_DATABASE
from app.config import Settings
from app.datasets.context import load_data
from app.db import evaluations as db
from app.db.evaluations import (
    EvaluationAdvisor,
    EvaluationDetail,
    EvaluationFilters,
    EvaluationNotFoundError,
    EvaluationPage,
    EvaluationSummary,
    NewEvaluation,
    PlanBChange,
    PlanBState,
    PoolEvaluationStore,
    next_plan_b_status,
)
from app.db.pool import Pool
from app.main import create_app
from app.schemas import evaluations as schemas
from tests.api.conftest import NO_DATA_DIR, offline_settings

HIGH_RISK_ZONE = "el_porvenir"  # el motor de demostración trae oferta de plan B
LOW_RISK_ZONE = "trujillo_cercado"  # sin oferta de plan B
DEMO_REGIONS = {z.id: z.region for z in load_data(NO_DATA_DIR).zones}


class MemoryStore:
    """Evaluaciones en memoria con las mismas transiciones y filtros que la base."""

    regions: ClassVar[dict[str, str]] = DEMO_REGIONS  # zona → región, como `zones.region`
    # asesor → (nombre, agencia), como el left join con `perfiles`
    profiles: ClassVar[dict[UUID, tuple[str, str | None]]] = {}

    def __init__(self) -> None:
        self.saved: dict[UUID, NewEvaluation] = {}
        self._status: dict[UUID, db.PlanBStatus] = {}
        self._history: dict[UUID, list[PlanBChange]] = {}
        self._created: dict[UUID, datetime] = {}

    def save(self, e: NewEvaluation) -> None:
        self.saved[e.id] = e
        self._status[e.id] = "not_offered"
        self._history[e.id] = []
        # Un microsegundo más por cada una: el orden no depende de la resolución del reloj.
        self._created[e.id] = datetime.now(tz=UTC) + timedelta(microseconds=len(self._created))

    def _summary(self, e: NewEvaluation) -> EvaluationSummary:
        state = self.plan_b_state(e.id)
        kind = "seasonal_plan_b" if state.has_plan_b_offer else "seasonal"
        name, agency = self._profile(e.advisor_id)
        p_late = next(s["p_late_weighted"] for s in e.response["schedules"] if s["kind"] == kind)
        return EvaluationSummary(
            id=e.id,
            created_at=self._created[e.id],
            advisor_id=e.advisor_id,
            business_type_id=e.business_type_id,
            business_type_name=e.business_type_id,
            zone_id=e.zone_id,
            zone_name=e.zone_id,
            region=self.regions[e.zone_id],
            amount=e.request["amount"],
            term_months=e.request["term_months"],
            recommended_kind=kind,
            p_late_weighted=p_late,
            plan_b_status=state.status,
            has_plan_b_offer=state.has_plan_b_offer,
            demo_data=e.demo_data,
            advisor_name=name,
            advisor_agency=agency,
        )

    def _profile(self, advisor_id: UUID | None) -> tuple[str | None, str | None]:
        return self.profiles.get(advisor_id, (None, None)) if advisor_id else (None, None)

    def advisors(self, region: str | None = None) -> list[EvaluationAdvisor]:
        counts: dict[UUID, int] = {}
        for e in self.saved.values():
            if e.advisor_id and (region is None or self.regions[e.zone_id] == region):
                counts[e.advisor_id] = counts.get(e.advisor_id, 0) + 1
        found = [EvaluationAdvisor(a, *self._profile(a), n) for a, n in counts.items()]
        return sorted(found, key=lambda a: (a.name is None, a.name or "", str(a.id)))

    def _matches(self, e: NewEvaluation, f: EvaluationFilters) -> bool:
        return (
            (f.advisor_id is None or e.advisor_id == f.advisor_id)
            and (f.region is None or self.regions[e.zone_id] == f.region)
            and (f.zone_id is None or e.zone_id == f.zone_id)
            and (f.business_type_id is None or e.business_type_id == f.business_type_id)
            and (f.evaluation_id is None or e.id == f.evaluation_id)
        )

    def page(self, filters: EvaluationFilters) -> EvaluationPage:
        rows = [self._summary(e) for e in self.saved.values() if self._matches(e, filters)]
        rows.sort(key=lambda r: r.created_at, reverse=True)
        chunk = rows[filters.offset : filters.offset + filters.limit + 1]
        return EvaluationPage(items=chunk[: filters.limit], has_more=len(chunk) > filters.limit)

    def detail(self, evaluation_id: UUID) -> EvaluationDetail:
        if evaluation_id not in self.saved:
            raise EvaluationNotFoundError(str(evaluation_id))
        e = self.saved[evaluation_id]
        return EvaluationDetail(summary=self._summary(e), request=e.request, response=e.response)

    def plan_b_state(self, evaluation_id: UUID) -> PlanBState:
        if evaluation_id not in self.saved:
            raise EvaluationNotFoundError(str(evaluation_id))
        schedules = self.saved[evaluation_id].response["schedules"]
        return PlanBState(
            evaluation_id=evaluation_id,
            status=self._status[evaluation_id],
            has_plan_b_offer=any(s["plan_b"] is not None for s in schedules),
            history=list(self._history[evaluation_id]),
            advisor_id=self.saved[evaluation_id].advisor_id,
            region=self.regions.get(self.saved[evaluation_id].zone_id),
        )

    def change_plan_b(
        self,
        evaluation_id: UUID,
        action: db.PlanBAction,
        note: str | None,
        changed_by: UUID | None = None,
    ) -> PlanBState:
        state = self.plan_b_state(evaluation_id)
        target = next_plan_b_status(state.status, action, state.has_plan_b_offer)
        change = PlanBChange(state.status, target, changed_by, note, datetime.now(tz=UTC))
        self._history[evaluation_id].append(change)
        self._status[evaluation_id] = target
        return self.plan_b_state(evaluation_id)


class FailingStore(MemoryStore):
    def save(self, e: NewEvaluation) -> None:
        raise RuntimeError("se cayó la red")


def _client_with(store: object) -> TestClient:
    app = create_app(offline_settings())
    app.dependency_overrides[get_evaluation_store] = lambda: store
    return TestClient(app)


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def store_client(store) -> Iterator[TestClient]:
    with _client_with(store) as c:
        yield c


def _evaluate(client: TestClient, payload: dict[str, object], zone: str = HIGH_RISK_ZONE) -> str:
    response = client.post("/api/v1/schedules", json={**payload, "zone": zone})
    assert response.status_code == 200
    evaluation_id = response.json()["evaluation_id"]
    assert evaluation_id is not None
    return evaluation_id


def _act(client: TestClient, evaluation_id: str, action: str, note: str | None = None):
    return client.post(
        f"/api/v1/evaluations/{evaluation_id}/plan-b", json={"action": action, "note": note}
    )


# ---------------------------------------------------------------------------------
# Guardar cada evaluación sin bloquear la respuesta
# ---------------------------------------------------------------------------------


def test_schema_literals_match_db_literals():
    assert get_args(schemas.PlanBStatus) == get_args(db.PlanBStatus)
    assert get_args(schemas.PlanBAction) == get_args(db.PlanBAction)


def test_offline_response_has_no_evaluation_id(client, valid_payload):
    response = client.post("/api/v1/schedules", json=valid_payload)
    assert response.status_code == 200
    assert response.json()["evaluation_id"] is None


def test_saves_the_evaluation_with_the_returned_id(store_client, store, valid_payload):
    data = store_client.post("/api/v1/schedules", json=valid_payload).json()
    saved = store.saved[UUID(data["evaluation_id"])]
    # La solicitud validada (con los valores por defecto del perfil), sin datos personales.
    assert saved.request["amount"] == valid_payload["amount"]
    assert saved.request["profile"]["weak_months"] == valid_payload["profile"]["weak_months"]
    assert saved.response == data
    assert (saved.business_type_id, saved.zone_id) == ("footwear", "el_porvenir")
    assert saved.enfen_status == data["enfen_status"]
    assert saved.compute_time_ms == data["compute_time_ms"]
    assert saved.demo_data is True
    assert saved.advisor_id is None


async def _post_raw(app: FastAPI, path: str, payload: object, events: list[str]) -> None:
    """POST directo por ASGI que anota cuándo termina de enviarse la respuesta."""
    body = json.dumps(payload).encode()
    received = False

    async def receive() -> Message:
        nonlocal received
        if not received:
            received = True
            return {"type": "http.request", "body": body, "more_body": False}
        await asyncio.sleep(3600)  # el cliente nunca se desconecta
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            events.append(f"status {message['status']}")
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            events.append("response sent")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"test"), (b"content-type", b"application/json")],
        "client": ("test", 1234),
        "server": ("test", 80),
    }
    await asyncio.wait_for(app(scope, receive, send), timeout=30)


def test_response_is_sent_before_the_evaluation_is_saved(valid_payload):
    events: list[str] = []

    class RecordingStore(MemoryStore):
        def save(self, e: NewEvaluation) -> None:
            events.append("save started")
            super().save(e)

    store = RecordingStore()
    app = create_app(offline_settings())
    app.dependency_overrides[get_evaluation_store] = lambda: store
    with TestClient(app):  # solo para el lifespan, que carga el contexto
        asyncio.run(_post_raw(app, "/api/v1/schedules", valid_payload, events))
    assert events == ["status 200", "response sent", "save started"]
    assert len(store.saved) == 1


def test_save_failure_does_not_break_the_response(valid_payload, caplog):
    with _client_with(FailingStore()) as c, caplog.at_level(logging.WARNING):
        response = c.post("/api/v1/schedules", json=valid_payload)
    assert response.status_code == 200
    assert response.json()["evaluation_id"] is not None
    assert len(response.json()["schedules"]) == 3
    assert any("No se guardó la evaluación" in r.getMessage() for r in caplog.records)


@pytest.fixture
def unreachable_pool() -> Iterator[Pool]:
    """Pool hacia un puerto cerrado: como Supabase caído, sin salir de la máquina."""
    pool = Pool(
        "host=127.0.0.1 port=9 user=x dbname=x connect_timeout=1",
        min_size=1,
        max_size=1,
        timeout=0.5,
        open=False,
    )
    pool.open(wait=False)
    yield pool
    pool.close()


def test_database_down_still_answers_and_logs(valid_payload, unreachable_pool, caplog):
    with _client_with(PoolEvaluationStore(unreachable_pool)) as c, caplog.at_level(logging.WARNING):
        response = c.post("/api/v1/schedules", json=valid_payload)
        plan_b = c.get(f"/api/v1/evaluations/{response.json()['evaluation_id']}/plan-b")
    assert response.status_code == 200
    assert any("No se guardó la evaluación" in r.getMessage() for r in caplog.records)
    assert plan_b.status_code == 503
    assert "Supabase no respondió" in plan_b.json()["detail"]


# ---------------------------------------------------------------------------------
# Flujo del plan B
# ---------------------------------------------------------------------------------


def test_plan_b_without_database_returns_503(client):
    response = client.post(f"/api/v1/evaluations/{uuid4()}/plan-b", json={"action": "offer"})
    assert response.status_code == 503
    assert response.json()["detail"] == NO_DATABASE


def test_new_evaluation_starts_not_offered(store_client, valid_payload):
    evaluation_id = _evaluate(store_client, valid_payload)
    data = store_client.get(f"/api/v1/evaluations/{evaluation_id}/plan-b").json()
    assert data["evaluation_id"] == evaluation_id
    assert data["status"] == "not_offered"
    assert data["has_plan_b_offer"] is True
    assert data["allowed_actions"] == ["offer"]
    assert data["over_indebtedness_reminder"] is None
    assert data["history"] == []


def test_offer_accept_confirm_reminds_over_indebtedness(store_client, valid_payload):
    evaluation_id = _evaluate(store_client, valid_payload)

    offered = _act(store_client, evaluation_id, "offer", "Simulación enviada").json()
    assert offered["status"] == "offered"
    assert offered["allowed_actions"] == ["accept", "reject"]
    assert offered["over_indebtedness_reminder"] is None

    accepted = _act(store_client, evaluation_id, "accept").json()
    assert accepted["status"] == "accepted"
    assert accepted["allowed_actions"] == ["confirm"]
    assert "central de riesgos" in accepted["over_indebtedness_reminder"]
    assert "otras entidades" in accepted["over_indebtedness_reminder"]

    confirmed = _act(store_client, evaluation_id, "confirm").json()
    assert confirmed["status"] == "confirmed"
    assert confirmed["allowed_actions"] == ["revert"]  # solo si el cliente ya no lo quiere
    assert "sobreendeudamiento" in confirmed["over_indebtedness_reminder"]
    assert [(h["from_status"], h["to_status"]) for h in confirmed["history"]] == [
        ("not_offered", "offered"),
        ("offered", "accepted"),
        ("accepted", "confirmed"),
    ]
    assert confirmed["history"][0]["note"] == "Simulación enviada"


def test_client_can_reject_and_then_nothing_is_confirmed(store_client, valid_payload):
    evaluation_id = _evaluate(store_client, valid_payload)
    _act(store_client, evaluation_id, "offer")
    rejected = _act(store_client, evaluation_id, "reject").json()
    assert rejected["status"] == "rejected"
    assert rejected["over_indebtedness_reminder"] is None
    assert _act(store_client, evaluation_id, "confirm").status_code == 409


def test_client_can_revert_a_confirmed_plan_b(store_client, valid_payload):
    evaluation_id = _evaluate(store_client, valid_payload)
    for step in ("offer", "accept", "confirm"):
        assert _act(store_client, evaluation_id, step).status_code == 200

    reverted = _act(store_client, evaluation_id, "revert", "Cliente prefiere seguir igual").json()

    assert reverted["status"] == "reverted"
    assert reverted["allowed_actions"] == []
    assert reverted["over_indebtedness_reminder"] is None
    assert reverted["history"][-1]["from_status"] == "confirmed"
    assert reverted["history"][-1]["to_status"] == "reverted"
    assert reverted["history"][-1]["note"] == "Cliente prefiere seguir igual"


@pytest.mark.parametrize(
    ("previous", "action"),
    [
        ([], "accept"),  # el cliente no acepta lo que no se le ofreció
        ([], "reject"),
        ([], "confirm"),  # nunca de oficio
        (["offer"], "offer"),
        (["offer"], "confirm"),  # confirmar exige que el cliente acepte antes
        (["offer", "accept"], "reject"),
        (["offer", "accept", "confirm"], "confirm"),
        (["offer", "accept"], "revert"),  # antes de confirmar no hay nada que revertir
        (["offer", "reject"], "revert"),
        (["offer", "accept", "confirm", "revert"], "revert"),
        (["offer", "accept", "confirm", "revert"], "offer"),  # revertido es final
    ],
)
def test_invalid_transition_returns_409(store_client, valid_payload, previous, action):
    evaluation_id = _evaluate(store_client, valid_payload)
    for step in previous:
        assert _act(store_client, evaluation_id, step).status_code == 200
    before = store_client.get(f"/api/v1/evaluations/{evaluation_id}/plan-b").json()

    response = _act(store_client, evaluation_id, action)

    assert response.status_code == 409
    assert "No se puede" in response.json()["detail"]
    assert store_client.get(f"/api/v1/evaluations/{evaluation_id}/plan-b").json() == before


def test_cannot_offer_without_plan_b_offer(store_client, valid_payload):
    evaluation_id = _evaluate(store_client, valid_payload, zone=LOW_RISK_ZONE)
    state = store_client.get(f"/api/v1/evaluations/{evaluation_id}/plan-b").json()
    assert state["has_plan_b_offer"] is False
    assert state["allowed_actions"] == []

    response = _act(store_client, evaluation_id, "offer")
    assert response.status_code == 409
    assert "no tiene oferta de plan B" in response.json()["detail"]


def test_unknown_evaluation_returns_404(store_client):
    response = _act(store_client, str(uuid4()), "offer")
    assert response.status_code == 404
    assert store_client.get(f"/api/v1/evaluations/{uuid4()}/plan-b").status_code == 404


@pytest.mark.parametrize(
    ("path_id", "body"),
    [
        ("no-es-un-uuid", {"action": "offer"}),
        (None, {"action": "activate"}),  # el motor no activa nada solo
        (None, {"action": "offer", "note": "x" * 501}),
        (None, {"action": "offer", "extra": 1}),
    ],
)
def test_rejects_malformed_requests(store_client, path_id, body):
    response = store_client.post(f"/api/v1/evaluations/{path_id or uuid4()}/plan-b", json=body)
    assert response.status_code == 422


# ---------------------------------------------------------------------------------
# De punta a punta contra un Postgres desechable (--db-url)
# ---------------------------------------------------------------------------------


@pytest.fixture
def pg_url(request: pytest.FixtureRequest) -> str:
    url = request.config.getoption("--db-url")
    if not url:
        pytest.skip("sin --db-url: tests contra Postgres desactivados")
    if "supabase" in url:
        pytest.fail("--db-url apunta a Supabase: los tests vacían tablas, usar un Postgres local")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "truncate public.enfen_status, public.evaluations, public.business_types, "
            "public.zones restart identity cascade"
        )
    return url


def _db_client(url: str) -> TestClient:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=url,
        offline_mode=False,
        data_dir=NO_DATA_DIR,  # catálogo de demostración, como el resto de los tests de la API
        auth_required=False,
    )
    return TestClient(create_app(settings))


def _load_catalogs(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "insert into public.business_types (id, name, bcrp_sector) "
            "values ('footwear', 'Calzado', 'manufacturing')"
        )
        conn.execute(
            "insert into public.zones (id, name, province, region) "
            "values ('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad')"
        )


def test_end_to_end_with_postgres(pg_url, valid_payload):
    _load_catalogs(pg_url)
    with _db_client(pg_url) as c:
        c.put("/api/v1/enfen/status", json={"status": "alert"})
        evaluation_id = _evaluate(c, valid_payload)
        for action in ("offer", "accept"):
            assert _act(c, evaluation_id, action).status_code == 200
        confirmed = _act(c, evaluation_id, "confirm").json()
        assert _act(c, evaluation_id, "confirm").status_code == 409

    assert confirmed["status"] == "confirmed"
    assert confirmed["over_indebtedness_reminder"] is not None
    assert len(confirmed["history"]) == 3
    with psycopg.connect(pg_url) as conn:
        row = conn.execute(
            "select e.plan_b_status, e.demo_data, s.status, e.response ->> 'evaluation_id' "
            "from public.evaluations e left join public.enfen_status s on s.id = e.enfen_status_id"
        ).fetchone()
    assert row == ("confirmed", True, "alert", evaluation_id)


def test_missing_catalogs_do_not_break_the_response(pg_url, valid_payload, caplog):
    with _db_client(pg_url) as c, caplog.at_level(logging.WARNING):
        response = c.post("/api/v1/schedules", json=valid_payload)
        evaluation_id = response.json()["evaluation_id"]
        plan_b = c.get(f"/api/v1/evaluations/{evaluation_id}/plan-b")
    assert response.status_code == 200
    assert any("catálogos" in r.getMessage() for r in caplog.records)
    assert plan_b.status_code == 404
