"""Rol del usuario en `public.perfiles` (lo crea el trigger de Supabase Auth al registrarse)."""

from typing import Literal, get_args
from uuid import UUID

from psycopg import Connection

Role = Literal["asesor", "gerente"]
ROLES: tuple[Role, ...] = get_args(Role)

# Nombres anteriores a la migración 20261204000007_roles_asesor_gerente: una base que
# todavía no la tiene sigue funcionando, con el rol equivalente.
LEGACY_ROLES: dict[str, Role] = {
    "analista": "asesor",
    "supervisor": "gerente",
    "gerente_negocios": "gerente",
    "gerente_regional": "gerente",
}

_SELECT_ROLE = "select rol from public.perfiles where id = %s"


def fetch_role(conn: Connection, user_id: UUID) -> Role | None:
    """Rol del usuario, o None si no tiene perfil o el rol es desconocido."""
    row = conn.execute(_SELECT_ROLE, (user_id,)).fetchone()
    if row is None:
        return None
    value = row[0]
    if value in ROLES:
        return value
    return LEGACY_ROLES.get(value) if isinstance(value, str) else None
