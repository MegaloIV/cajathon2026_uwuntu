"""Rol del usuario en `public.perfiles` (lo crea el trigger de Supabase Auth al registrarse)."""

from typing import Literal, get_args
from uuid import UUID

from psycopg import Connection

Role = Literal["analista", "supervisor", "gerente_negocios", "gerente_regional"]
ROLES: tuple[Role, ...] = get_args(Role)

_SELECT_ROLE = "select rol from public.perfiles where id = %s"


def fetch_role(conn: Connection, user_id: UUID) -> Role | None:
    """Rol del usuario, o None si no tiene perfil o el rol es desconocido."""
    row = conn.execute(_SELECT_ROLE, (user_id,)).fetchone()
    if row is None or row[0] not in ROLES:
        return None
    return row[0]
