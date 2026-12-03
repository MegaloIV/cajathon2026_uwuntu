from datetime import date

import psycopg

from app.datasets.enfen_status import (
    FALLBACK_NOTICE,
    EnfenStore,
    load_enfen_store,
    read_fallback_status,
)
from app.db.enfen import CurrentEnfenStatus
from app.db.pool import Pool

FALLBACK = CurrentEnfenStatus("watch", None, "respaldo", date(2026, 11, 28))


def test_without_database_uses_fallback_without_notice():
    store, notices = load_enfen_store(None, FALLBACK)
    assert store.current() == FALLBACK
    assert notices == []


def test_unreachable_database_uses_fallback_and_warns():
    # Puerto cerrado en localhost: falla rápido, sin internet.
    pool = Pool(
        "host=127.0.0.1 port=9 dbname=x user=x connect_timeout=1",
        min_size=1,
        timeout=1,
        open=False,
    )
    pool.open(wait=False)
    try:
        store, notices = load_enfen_store(pool, FALLBACK)
    finally:
        pool.close()
    assert store.current() == FALLBACK
    assert notices == [FALLBACK_NOTICE]


def test_demo_change_survives_a_failed_save():
    def failing_save(_: CurrentEnfenStatus) -> None:
        raise psycopg.OperationalError("sin conexión")

    store = EnfenStore(FALLBACK, failing_save)
    new = store.update("alert", "strong", date(2026, 12, 3))
    assert store.current() == new
    assert (new.status, new.changed_in_demo) == ("alert", True)


def test_demo_change_is_saved():
    saved: list[CurrentEnfenStatus] = []
    store = EnfenStore(FALLBACK, saved.append)
    new = store.update("inactive", None, date(2026, 12, 3))
    assert saved == [new]


def test_reads_the_saved_enfen_bulletin(tmp_path):
    (tmp_path / "fallback").mkdir()
    (tmp_path / "fallback" / "enfen_status.json").write_text(
        '{"status": "alert", "expected_magnitude": "extraordinary",'
        ' "source": "Comunicado Oficial ENFEN N.° 21-2026", "issued_on": "2026-11-30"}',
        encoding="utf-8",
    )
    s = read_fallback_status(tmp_path)
    assert s is not None
    assert (s.status, s.expected_magnitude, s.issued_on) == (
        "alert",
        "extraordinary",
        date(2026, 11, 30),
    )


def test_invalid_or_missing_bulletin_gives_none(tmp_path):
    assert read_fallback_status(tmp_path) is None
    (tmp_path / "fallback").mkdir()
    (tmp_path / "fallback" / "enfen_status.json").write_text(
        '{"status": "panic"}', encoding="utf-8"
    )
    assert read_fallback_status(tmp_path) is None
