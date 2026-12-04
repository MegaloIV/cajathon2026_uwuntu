"""SQL de app/db/restructuring.py contra un Postgres desechable con las migraciones (--db-url)."""

from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest

from app.db.pool import Pool
from app.db.restructuring import (
    Contract,
    InvalidRestructuringTransitionError,
    NewRestructuringRequest,
    PoolRestructuringStore,
    RestructuringNotFoundError,
    change_status,
    fetch_request,
    insert_request,
    list_requests,
)

CONTRACT = Contract(number="RP-20261204-ABCDEF12", body={"contract_number": "RP-20261204"})


@pytest.fixture
def db(conn) -> Iterator[psycopg.Connection]:
    """Conexión con las solicitudes vacías."""
    conn.execute("truncate public.restructuring_requests restart identity cascade")
    yield conn
    conn.execute("reset role")


def _new(**changes) -> NewRestructuringRequest:
    fields = {
        "id": uuid4(),
        "advisor_id": None,
        "request": {"evaluation": {"outstanding_principal": 8000}, "options": []},
        "chosen_option": {"kind": "reschedule", "regular_installment": 500, "term_months": 20},
        "client_requested": True,
        **changes,
    }
    return NewRestructuringRequest(**fields)


def _saved(db, **changes) -> UUID:
    r = _new(**changes)
    insert_request(db, r)
    return r.id


def test_insert_starts_requested_with_creation_in_history(db):
    r = _new(note="Lo pidió en agencia")
    insert_request(db, r)
    stored = fetch_request(db, r.id)
    assert stored.status == "requested"
    assert stored.client_requested is True
    assert stored.overindebtedness_checked is False
    assert stored.chosen_option == r.chosen_option
    assert stored.contract is None
    assert [(c.from_status, c.to_status, c.note) for c in stored.history] == [
        (None, "requested", "Lo pidió en agencia")
    ]


def test_full_flow_confirms_with_contract(db):
    request_id = _saved(db)
    for action in ("offer", "accept"):
        change_status(db, request_id, action)
    assert change_status(db, request_id, "confirm", contract=CONTRACT) == "confirmed"
    stored = fetch_request(db, request_id)
    assert stored.status == "confirmed"
    assert stored.overindebtedness_checked is True
    assert (stored.contract_number, stored.contract) == (CONTRACT.number, CONTRACT.body)
    assert [c.to_status for c in stored.history] == [
        "requested",
        "offered",
        "accepted",
        "confirmed",
    ]


def test_confirm_without_contract_changes_nothing(db):
    request_id = _saved(db)
    for action in ("offer", "accept"):
        change_status(db, request_id, action)
    with pytest.raises(ValueError, match="contrato"):
        change_status(db, request_id, "confirm")
    assert fetch_request(db, request_id).status == "accepted"


@pytest.mark.parametrize(
    ("previous", "action"),
    [([], "accept"), ([], "confirm"), (["offer"], "offer"), (["offer", "reject"], "accept")],
)
def test_invalid_transition_changes_nothing(db, previous, action):
    request_id = _saved(db)
    for step in previous:
        change_status(db, request_id, step)
    before = fetch_request(db, request_id)
    with pytest.raises(InvalidRestructuringTransitionError):
        change_status(db, request_id, action, contract=CONTRACT)
    after = fetch_request(db, request_id)
    assert (after.status, len(after.history)) == (before.status, len(before.history))


def test_unknown_request_raises_not_found(db):
    with pytest.raises(RestructuringNotFoundError):
        fetch_request(db, uuid4())
    with pytest.raises(RestructuringNotFoundError):
        change_status(db, uuid4(), "offer")


def test_database_requires_client_request(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_request(db, _new(client_requested=False))
    assert db.execute("select count(*) from public.restructuring_requests").fetchone() == (0,)


def test_database_rejects_confirmed_without_contract(db):
    request_id = _saved(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "update public.restructuring_requests set status = 'confirmed' where id = %s",
            (request_id,),
        )


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (None, "offered"),
        ("requested", "accepted"),
        ("requested", "confirmed"),
        ("rejected", "accepted"),
        ("confirmed", "requested"),
    ],
)
def test_database_rejects_invalid_transitions_in_history(db, from_status, to_status):
    request_id = _saved(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into public.restructuring_status_history (request_id, from_status, to_status) "
            "values (%s, %s, %s)",
            (request_id, from_status, to_status),
        )


def test_list_filters_by_advisor_and_orders_most_recent_first(db):
    mine, other = uuid4(), uuid4()
    db.execute("insert into auth.users (id) values (%s), (%s)", (mine, other))
    first = _saved(db, advisor_id=mine)
    _saved(db, advisor_id=other)
    last = _saved(db, advisor_id=mine)
    assert [r.id for r in list_requests(db, mine, 10)] == [last, first]
    assert len(list_requests(db, None, 10)) == 3
    assert len(list_requests(db, None, 2)) == 2


@pytest.fixture
def zones(db):
    """Dos zonas de regiones distintas en el catálogo de Supabase."""
    db.execute(
        "insert into public.zones (id, name, province, region) values "
        "('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad'), "
        "('miraflores', 'Miraflores', 'Lima', 'Lima') on conflict (id) do nothing"
    )


def test_stores_zone_with_name_and_region(db, zones):
    request_id = _saved(db, zone_id="el_porvenir")
    stored = fetch_request(db, request_id)
    assert (stored.zone_id, stored.zone_name, stored.zone_region) == (
        "el_porvenir",
        "El Porvenir",
        "La Libertad",
    )


def test_old_requests_without_zone_have_no_region(db):
    stored = fetch_request(db, _saved(db))
    assert (stored.zone_id, stored.zone_name, stored.zone_region) == (None, None, None)


def test_database_rejects_unknown_zone(db):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        insert_request(db, _new(zone_id="zona_que_no_existe"))


def test_list_filters_by_region(db, zones):
    north = _saved(db, zone_id="el_porvenir")
    lima = _saved(db, zone_id="miraflores")
    without_zone = _saved(db)
    assert [r.id for r in list_requests(db, None, 10, "La Libertad")] == [north]
    assert [r.id for r in list_requests(db, None, 10, "Lima")] == [lima]
    assert {r.id for r in list_requests(db, None, 10)} == {north, lima, without_zone}
    assert list_requests(db, None, 10, "Piura") == []


def test_advisor_sees_only_own_requests_and_history(db):
    mine, other = uuid4(), uuid4()
    db.execute("insert into auth.users (id) values (%s), (%s)", (mine, other))
    own_id = _saved(db, advisor_id=mine)
    _saved(db, advisor_id=other)

    db.execute("set role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(mine),))
    visible = db.execute("select id from public.restructuring_requests").fetchall()
    history = db.execute("select request_id from public.restructuring_status_history").fetchall()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("update public.restructuring_requests set status = 'offered'")

    assert visible == [(own_id,)]
    assert history == [(own_id,)]


def test_anon_cannot_read(db):
    _saved(db)
    db.execute("set role anon")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("select id from public.restructuring_requests")


def test_pool_store_creates_lists_and_moves(db, db_url):
    r = _new()
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        store = PoolRestructuringStore(pool)
        assert store.create(r).status == "requested"
        assert [s.id for s in store.recent(None, 5)] == [r.id]
        state = store.change(r.id, "offer", "Enviada por WhatsApp")
    assert state.status == "offered"
    assert state.history[-1].note == "Enviada por WhatsApp"


# ---------------------------------------------------------------------------------
# Nombre y agencia del asesor (left join con perfiles)
# ---------------------------------------------------------------------------------


def test_list_and_detail_bring_the_advisor_name_from_perfiles(db):
    named, unnamed, without_profile = uuid4(), uuid4(), uuid4()
    db.execute(
        "insert into auth.users (id, raw_user_meta_data) values (%s, '{}'), (%s, '{}'), (%s, '{}')",
        (named, unnamed, without_profile),
    )
    try:
        db.execute(
            "update public.perfiles set nombre = ' Ana Torres ', agencia = 'Agencia Centro' "
            "where id = %s",
            (named,),
        )
        db.execute("update public.perfiles set nombre = '  ' where id = %s", (unnamed,))
        db.execute("delete from public.perfiles where id = %s", (without_profile,))
        named_id = _saved(db, advisor_id=named)
        unnamed_id = _saved(db, advisor_id=unnamed)
        orphan_id = _saved(db, advisor_id=without_profile)
        no_advisor_id = _saved(db)
        listed = {r.id: (r.advisor_name, r.advisor_agency) for r in list_requests(db, None, 10)}
        assert listed == {
            named_id: ("Ana Torres", "Agencia Centro"),
            unnamed_id: (None, None),  # nombre en blanco: el frontend cae al id corto
            orphan_id: (None, None),  # sin fila en perfiles
            no_advisor_id: (None, None),
        }
        detail = fetch_request(db, named_id)
        assert (detail.advisor_name, detail.advisor_agency) == ("Ana Torres", "Agencia Centro")
        assert [c.to_status for c in detail.history] == ["requested"]
    finally:
        db.execute(
            "delete from auth.users where id in (%s, %s, %s)", (named, unnamed, without_profile)
        )
