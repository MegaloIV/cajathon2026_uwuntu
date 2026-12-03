from datetime import date

import psycopg
import pytest

from app.datasets.enfen_status import load_enfen_store
from app.db.enfen import CurrentEnfenStatus, fetch_current, insert_status
from app.db.pool import Pool

WATCH = CurrentEnfenStatus("watch", "moderate", "Comunicado de prueba", date(2026, 11, 28))
FALLBACK = CurrentEnfenStatus("inactive", None, "respaldo", date(2026, 1, 1))


def test_empty_table_has_no_current_status(conn):
    assert fetch_current(conn) is None


def test_current_status_is_the_last_inserted(conn):
    insert_status(conn, CurrentEnfenStatus("inactive", None, "antes", date(2026, 10, 1)))
    insert_status(conn, WATCH)
    assert fetch_current(conn) == WATCH


def test_rejects_old_spanish_values(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert_status(conn, CurrentEnfenStatus("alerta", None, "x", date(2026, 12, 1)))  # pyright: ignore[reportArgumentType]


def test_store_loads_from_db_and_saves_demo_changes(conn, db_url):
    insert_status(conn, WATCH)
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        store, notices = load_enfen_store(pool, FALLBACK)
        assert notices == []
        assert store.current() == WATCH

        store.update("alert", "strong", date(2026, 12, 3))

    saved = fetch_current(conn)
    assert saved is not None
    assert (saved.status, saved.expected_magnitude, saved.changed_in_demo) == (
        "alert",
        "strong",
        True,
    )


def test_store_uses_fallback_when_table_is_empty(conn, db_url):
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        store, notices = load_enfen_store(pool, FALLBACK)
    assert store.current() == FALLBACK
    assert notices == []
