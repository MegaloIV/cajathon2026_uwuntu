"""Rol en public.perfiles (lo crea el trigger de Supabase Auth al registrarse)."""

from uuid import uuid4

from app.db.profiles import fetch_role


def test_new_user_is_an_analyst_until_promoted(conn):
    user = uuid4()
    conn.execute("insert into auth.users (id, raw_user_meta_data) values (%s, '{}')", (user,))
    try:
        assert fetch_role(conn, user) == "analista"  # el trigger crea el perfil
        conn.execute("update public.perfiles set rol = 'gerente_regional' where id = %s", (user,))
        assert fetch_role(conn, user) == "gerente_regional"
    finally:
        conn.execute("delete from auth.users where id = %s", (user,))


def test_user_without_profile_has_no_role(conn):
    assert fetch_role(conn, uuid4()) is None
