"""Rol en public.perfiles (lo crea el trigger de Supabase Auth al registrarse)."""

from uuid import uuid4

import psycopg
import pytest

from app.db.profiles import fetch_role


def test_new_user_is_an_advisor_until_promoted(conn):
    user = uuid4()
    conn.execute("insert into auth.users (id, raw_user_meta_data) values (%s, '{}')", (user,))
    try:
        assert fetch_role(conn, user) == "asesor"  # el trigger crea el perfil
        conn.execute("update public.perfiles set rol = 'gerente' where id = %s", (user,))
        assert fetch_role(conn, user) == "gerente"
    finally:
        conn.execute("delete from auth.users where id = %s", (user,))


@pytest.mark.parametrize(
    "old_role", ["analista", "supervisor", "gerente_negocios", "gerente_regional"]
)
def test_old_roles_are_rejected_by_the_database(conn, old_role):
    user = uuid4()
    conn.execute("insert into auth.users (id, raw_user_meta_data) values (%s, '{}')", (user,))
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("update public.perfiles set rol = %s where id = %s", (old_role, user))
    finally:
        conn.execute("delete from auth.users where id = %s", (user,))


def test_user_without_profile_has_no_role(conn):
    assert fetch_role(conn, uuid4()) is None


class _FakeConnection:
    """Devuelve una fila fija: prueba `fetch_role` sin Postgres."""

    def __init__(self, row: tuple[object, ...] | None) -> None:
        self.row = row

    def execute(self, _query: str, _params: tuple[object, ...]) -> "_FakeConnection":
        return self

    def fetchone(self) -> tuple[object, ...] | None:
        return self.row


@pytest.mark.parametrize(
    ("stored", "role"),
    [
        ("asesor", "asesor"),
        ("gerente", "gerente"),
        ("analista", "asesor"),
        ("supervisor", "gerente"),
        ("gerente_negocios", "gerente"),
        ("gerente_regional", "gerente"),
        ("administrador", None),
        (None, None),
        (7, None),
    ],
)
def test_fetch_role_maps_the_old_names(stored, role):
    assert fetch_role(_FakeConnection((stored,)), uuid4()) == role  # type: ignore[arg-type]  # conexión falsa


def test_fetch_role_without_profile_is_none():
    assert fetch_role(_FakeConnection(None), uuid4()) is None  # type: ignore[arg-type]  # conexión falsa
