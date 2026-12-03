"""SQL de app/db/evaluations.py contra un Postgres desechable con las migraciones (--db-url)."""

from collections.abc import Iterator
from datetime import date
from uuid import UUID, uuid4

import psycopg
import pytest

from app.db.enfen import CurrentEnfenStatus, insert_status
from app.db.evaluations import (
    EvaluationNotFoundError,
    InvalidPlanBTransitionError,
    NewEvaluation,
    PoolEvaluationStore,
    change_plan_b_status,
    fetch_evaluation,
    fetch_plan_b_history,
    fetch_plan_b_state,
    insert_evaluation,
)
from app.db.pool import Pool

TODAY = date(2026, 12, 3)
WITH_PLAN_B = {
    "schedules": [
        {"kind": "fixed", "plan_b": None},
        {"kind": "seasonal_plan_b", "plan_b": {"trigger": "ENFEN en alerta"}},
    ]
}
WITHOUT_PLAN_B = {
    "schedules": [{"kind": "fixed", "plan_b": None}, {"kind": "seasonal_plan_b", "plan_b": None}]
}


@pytest.fixture
def db(conn) -> Iterator[psycopg.Connection]:
    """Conexión con tablas vacías y un giro y una zona en los catálogos."""
    conn.execute(
        "truncate public.evaluations, public.business_types, public.zones restart identity cascade"
    )
    conn.execute(
        "insert into public.business_types (id, name, bcrp_sector) "
        "values ('footwear', 'Calzado', 'manufacturing')"
    )
    conn.execute(
        "insert into public.zones (id, name, province, region) "
        "values ('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad')"
    )
    yield conn
    conn.execute("reset role")


def _new(response: dict | None = None, **changes) -> NewEvaluation:
    fields = {
        "id": uuid4(),
        "business_type_id": "footwear",
        "zone_id": "el_porvenir",
        "request": {"business_type": "footwear", "zone": "el_porvenir", "amount": 15000},
        "response": WITH_PLAN_B if response is None else response,
        "compute_time_ms": 120,
        "demo_data": True,
        **changes,
    }
    return NewEvaluation(**fields)


def _saved(db, response: dict | None = None, **changes) -> UUID:
    e = _new(response, **changes)
    insert_evaluation(db, e)
    return e.id


def test_insert_and_read_back(db):
    e = _new()
    insert_evaluation(db, e)
    stored = fetch_evaluation(db, e.id)
    assert stored is not None
    assert (stored.id, stored.business_type_id, stored.zone_id) == (
        e.id,
        "footwear",
        "el_porvenir",
    )
    assert (stored.request, stored.response) == (e.request, e.response)
    assert (stored.compute_time_ms, stored.demo_data) == (120, True)
    assert (stored.advisor_id, stored.enfen_status_id) == (None, None)
    assert stored.plan_b_status == "not_offered"
    assert stored.has_plan_b_offer is True


def test_detects_response_without_plan_b_offer(db):
    stored = fetch_evaluation(db, _saved(db, WITHOUT_PLAN_B))
    assert stored is not None
    assert stored.has_plan_b_offer is False


def test_missing_evaluation_reads_as_none(db):
    assert fetch_evaluation(db, uuid4()) is None


def test_unknown_catalog_entry_violates_foreign_key(db):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        insert_evaluation(db, _new(business_type_id="no_cargado"))


@pytest.mark.parametrize(("used", "linked"), [("alert", True), ("watch", False)])
def test_links_current_enfen_status_only_if_it_matches(db, used, linked):
    insert_status(db, CurrentEnfenStatus("alert", "strong", "Comunicado de prueba", TODAY))
    current_id = db.execute("select id from public.enfen_status_current").fetchone()[0]
    stored = fetch_evaluation(db, _saved(db, enfen_status=used))
    assert stored is not None
    assert stored.enfen_status_id == (current_id if linked else None)


def test_explicit_enfen_status_id_wins(db):
    insert_status(db, CurrentEnfenStatus("watch", None, "antes", TODAY))
    first_id = db.execute("select id from public.enfen_status_current").fetchone()[0]
    insert_status(db, CurrentEnfenStatus("alert", None, "después", TODAY))
    stored = fetch_evaluation(db, _saved(db, enfen_status="alert", enfen_status_id=first_id))
    assert stored is not None
    assert stored.enfen_status_id == first_id


def test_offer_accept_confirm_records_history(db):
    evaluation_id = _saved(db)
    change_plan_b_status(db, evaluation_id, "offer", "Simulación enviada")
    change_plan_b_status(db, evaluation_id, "accept")
    last = change_plan_b_status(db, evaluation_id, "confirm")

    assert (last.from_status, last.to_status) == ("accepted", "confirmed")
    state = fetch_plan_b_state(db, evaluation_id)
    assert state.status == "confirmed"
    assert [(h.from_status, h.to_status, h.note) for h in state.history] == [
        ("not_offered", "offered", "Simulación enviada"),
        ("offered", "accepted", None),
        ("accepted", "confirmed", None),
    ]


def test_confirmed_plan_b_can_be_reverted(db):
    evaluation_id = _saved(db)
    for step in ("offer", "accept", "confirm"):
        change_plan_b_status(db, evaluation_id, step)
    last = change_plan_b_status(db, evaluation_id, "revert", "El cliente prefiere seguir igual")

    assert (last.from_status, last.to_status) == ("confirmed", "reverted")
    assert fetch_plan_b_state(db, evaluation_id).status == "reverted"


def test_client_rejects(db):
    evaluation_id = _saved(db)
    change_plan_b_status(db, evaluation_id, "offer")
    change_plan_b_status(db, evaluation_id, "reject")
    assert fetch_plan_b_state(db, evaluation_id).status == "rejected"


@pytest.mark.parametrize(
    ("previous", "action"),
    [
        ([], "accept"),
        ([], "confirm"),
        (["offer"], "confirm"),
        (["offer", "reject"], "accept"),
        (["offer", "accept", "confirm"], "offer"),
        (["offer", "accept"], "revert"),
        (["offer", "accept", "confirm", "revert"], "revert"),
    ],
)
def test_invalid_transition_changes_nothing(db, previous, action):
    evaluation_id = _saved(db)
    for step in previous:
        change_plan_b_status(db, evaluation_id, step)
    before = fetch_plan_b_state(db, evaluation_id)

    with pytest.raises(InvalidPlanBTransitionError):
        change_plan_b_status(db, evaluation_id, action)

    assert fetch_plan_b_state(db, evaluation_id) == before


def test_cannot_offer_without_plan_b_offer(db):
    evaluation_id = _saved(db, WITHOUT_PLAN_B)
    with pytest.raises(InvalidPlanBTransitionError, match="no tiene oferta de plan B"):
        change_plan_b_status(db, evaluation_id, "offer")
    assert fetch_plan_b_history(db, evaluation_id) == []


def test_unknown_evaluation_raises_not_found(db):
    with pytest.raises(EvaluationNotFoundError):
        change_plan_b_status(db, uuid4(), "offer")
    with pytest.raises(EvaluationNotFoundError):
        fetch_plan_b_state(db, uuid4())


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        ("not_offered", "accepted"),
        ("not_offered", "confirmed"),
        ("rejected", "accepted"),
        ("accepted", "reverted"),
        ("reverted", "confirmed"),
    ],
)
def test_database_rejects_invalid_transitions_in_history(db, from_status, to_status):
    evaluation_id = _saved(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into public.plan_b_status_history (evaluation_id, from_status, to_status) "
            "values (%s, %s, %s)",
            (evaluation_id, from_status, to_status),
        )


def test_database_rejects_unknown_plan_b_status(db):
    evaluation_id = _saved(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "update public.evaluations set plan_b_status = 'activated' where id = %s",
            (evaluation_id,),
        )


def test_advisor_sees_only_own_evaluations_and_history(db):
    mine, other = uuid4(), uuid4()
    db.execute("insert into auth.users (id) values (%s), (%s)", (mine, other))
    own_id = _saved(db, advisor_id=mine)
    other_id = _saved(db, advisor_id=other)
    for evaluation_id in (own_id, other_id):
        change_plan_b_status(db, evaluation_id, "offer")

    db.execute("set role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(mine),))
    visible = db.execute("select id from public.evaluations").fetchall()
    history = db.execute("select evaluation_id from public.plan_b_status_history").fetchall()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("update public.evaluations set plan_b_status = 'confirmed'")

    assert visible == [(own_id,)]
    assert history == [(own_id,)]


def test_service_role_sees_everything(db):
    _saved(db)
    db.execute("set role service_role")
    assert db.execute("select count(*) from public.plan_b_status_history").fetchone() == (0,)
    assert db.execute("select count(*) from public.evaluations").fetchone() == (1,)


def test_pool_store_saves_and_moves_plan_b(db, db_url):
    e = _new()
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        store = PoolEvaluationStore(pool)
        store.save(e)
        assert store.plan_b_state(e.id).status == "not_offered"
        state = store.change_plan_b(e.id, "offer", None)
    assert state.status == "offered"
    assert len(state.history) == 1
