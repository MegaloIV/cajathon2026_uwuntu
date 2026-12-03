"""Estado ENFEN en Supabase: tabla `enfen_status` (una fila por cambio) y su vigente.

Esquema: supabase/migrations/20261203000003_create_base.sql.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from psycopg import Connection

from app.domain.contract import EnfenStatus

Magnitude = Literal["weak", "moderate", "strong", "extraordinary"]


@dataclass(frozen=True)
class CurrentEnfenStatus:
    status: EnfenStatus
    expected_magnitude: Magnitude | None
    source: str
    issued_on: date
    changed_in_demo: bool = False


_SELECT_CURRENT = """
select status, expected_magnitude, source, issued_on, changed_in_demo
from public.enfen_status_current
"""

_INSERT = """
insert into public.enfen_status (status, expected_magnitude, source, issued_on, changed_in_demo)
values (%s, %s, %s, %s, %s)
"""


def fetch_current(conn: Connection) -> CurrentEnfenStatus | None:
    """El estado vigente (la última fila), o None si la tabla está vacía."""
    row = conn.execute(_SELECT_CURRENT).fetchone()
    if row is None:
        return None
    status, magnitude, source, issued_on, changed_in_demo = row
    return CurrentEnfenStatus(
        status=status,
        expected_magnitude=magnitude,
        source=source,
        issued_on=issued_on,
        changed_in_demo=changed_in_demo,
    )


def insert_status(conn: Connection, s: CurrentEnfenStatus) -> None:
    """Agrega un cambio de estado al historial; pasa a ser el vigente."""
    conn.execute(
        _INSERT, (s.status, s.expected_magnitude, s.source, s.issued_on, s.changed_in_demo)
    )
