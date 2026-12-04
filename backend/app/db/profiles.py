"""Rol y región del usuario en `public.perfiles` (lo crea el trigger de Supabase Auth).

`region` null: ve todas las regiones (gerente de negocios). Con valor (uno de `zones.region`):
gerente regional, la API le muestra solo esa región (migración 20261204000008_perfiles_region).
"""

from dataclasses import dataclass
from typing import Literal, get_args
from uuid import UUID

from psycopg import Connection
from psycopg.errors import UndefinedColumn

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
_SELECT_PROFILE = "select rol, region from public.perfiles where id = %s"


@dataclass(frozen=True)
class Profile:
    """Lo que la API necesita del perfil: el rol y, si es gerente regional, su región."""

    role: Role
    region: str | None = None


def _to_role(value: object) -> Role | None:
    if not isinstance(value, str):
        return None
    if value in ROLES:
        return value
    return LEGACY_ROLES.get(value)


def _to_region(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def fetch_role(conn: Connection, user_id: UUID) -> Role | None:
    """Rol del usuario, o None si no tiene perfil o el rol es desconocido."""
    row = conn.execute(_SELECT_ROLE, (user_id,)).fetchone()
    return None if row is None else _to_role(row[0])


def fetch_profile(conn: Connection, user_id: UUID) -> Profile | None:
    """Rol y región del usuario, o None si no tiene perfil o el rol es desconocido.

    Una base sin la migración de la región responde como si no la tuviera (ve todo).
    """
    try:
        with conn.transaction():
            row = conn.execute(_SELECT_PROFILE, (user_id,)).fetchone()
    except UndefinedColumn:
        role = fetch_role(conn, user_id)
        return None if role is None else Profile(role)
    if row is None:
        return None
    role = _to_role(row[0])
    return None if role is None else Profile(role, _to_region(row[1]))
