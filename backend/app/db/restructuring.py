"""Solicitudes de reprogramación en Supabase: alta, estados e historial.

Esquema: supabase/migrations/20261204000009_restructuring_requests.sql.

Entrevista con el experto financiero: se reprograma solo si el cliente lo solicita, con
una nueva evaluación; el asesor ofrece la simulación, el cliente acepta o rechaza y, si
aceptó, el asesor confirma tras revisar la central de riesgos y se emite el contrato
nuevo. Aquí solo se registra lo que decidieron el asesor y el cliente. Las transiciones
válidas viven en `TRANSITIONS` y la base las vuelve a comprobar en el historial.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol
from uuid import UUID

from psycopg import Connection, OperationalError
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout

from app.db.pool import Pool

RestructuringStatus = Literal["requested", "offered", "accepted", "rejected", "confirmed"]
RestructuringAction = Literal["offer", "accept", "reject", "confirm"]
JsonObject = dict[str, Any]  # cuerpo JSON de la API, tal como se guarda en jsonb

# Acción → (estado desde el que se puede, estado al que lleva).
TRANSITIONS: dict[RestructuringAction, tuple[RestructuringStatus, RestructuringStatus]] = {
    "offer": ("requested", "offered"),
    "accept": ("offered", "accepted"),
    "reject": ("offered", "rejected"),
    "confirm": ("accepted", "confirmed"),
}

_STATUS_LABELS: dict[RestructuringStatus, str] = {
    "requested": "solicitada",
    "offered": "ofrecida",
    "accepted": "aceptada",
    "rejected": "rechazada",
    "confirmed": "confirmada",
}
_ACTION_LABELS: dict[RestructuringAction, str] = {
    "offer": "ofrecer",
    "accept": "aceptar",
    "reject": "rechazar",
    "confirm": "confirmar",
}


class RestructuringNotFoundError(LookupError):
    """La solicitud no existe (o es de otro asesor)."""


class InvalidRestructuringTransitionError(ValueError):
    """La acción no vale desde el estado actual de la solicitud."""


class RestructuringUnavailableError(RuntimeError):
    """Supabase no respondió."""


@dataclass(frozen=True)
class NewRestructuringRequest:
    """Una solicitud por guardar: la nueva evaluación, las opciones y la elegida."""

    id: UUID
    advisor_id: UUID | None  # null solo con AUTH_REQUIRED=false
    request: JsonObject
    chosen_option: JsonObject
    client_requested: bool
    overindebtedness_checked: bool = False
    note: str | None = None


@dataclass(frozen=True)
class Contract:
    """Contrato nuevo que se emite al confirmar."""

    number: str
    body: JsonObject


@dataclass(frozen=True)
class RestructuringChange:
    """Una fila del historial: quién, cuándo y de qué estado a cuál (None en el alta)."""

    from_status: RestructuringStatus | None
    to_status: RestructuringStatus
    changed_by: UUID | None
    note: str | None
    changed_at: datetime


@dataclass(frozen=True)
class StoredRestructuringRequest:
    id: UUID
    advisor_id: UUID | None
    created_at: datetime
    request: JsonObject
    chosen_option: JsonObject
    client_requested: bool
    overindebtedness_checked: bool
    status: RestructuringStatus
    contract_number: str | None
    contract: JsonObject | None
    history: list[RestructuringChange] = field(default_factory=list)


# ---------------------------------------------------------------------------------
# Transiciones (sin base de datos)
# ---------------------------------------------------------------------------------


def next_status(current: RestructuringStatus, action: RestructuringAction) -> RestructuringStatus:
    """Estado al que lleva la acción; `InvalidRestructuringTransitionError` si no vale."""
    source, target = TRANSITIONS[action]
    if current != source:
        raise InvalidRestructuringTransitionError(
            f"No se puede {_ACTION_LABELS[action]} la reprogramación: está "
            f"{_STATUS_LABELS[current]} y solo se puede {_ACTION_LABELS[action]} cuando está "
            f"{_STATUS_LABELS[source]}."
        )
    return target


def allowed_actions(current: RestructuringStatus) -> list[RestructuringAction]:
    """Acciones que el asesor puede hacer ahora (para habilitar los botones)."""
    return [action for action, (source, _) in TRANSITIONS.items() if source == current]


# ---------------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------------

_INSERT = """
insert into public.restructuring_requests (
  id, advisor_id, request, chosen_option, client_requested, overindebtedness_checked
)
values (%s, %s, %s, %s, %s, %s)
"""

_SELECT = """
select id, advisor_id, created_at, request, chosen_option, client_requested,
       overindebtedness_checked, status, contract_number, contract
from public.restructuring_requests
where id = %s
"""

_LIST_ALL = """
select id, advisor_id, created_at, request, chosen_option, client_requested,
       overindebtedness_checked, status, contract_number, contract
from public.restructuring_requests
order by created_at desc, id
limit %s
"""

_LIST_OWN = """
select id, advisor_id, created_at, request, chosen_option, client_requested,
       overindebtedness_checked, status, contract_number, contract
from public.restructuring_requests
where advisor_id = %s
order by created_at desc, id
limit %s
"""

_SELECT_FOR_UPDATE = "select status from public.restructuring_requests where id = %s for update"

_UPDATE_STATUS = "update public.restructuring_requests set status = %s where id = %s"

_CONFIRM = """
update public.restructuring_requests
set status = 'confirmed', overindebtedness_checked = true, contract_number = %s,
    contract = %s, confirmed_at = now()
where id = %s
"""

_INSERT_HISTORY = """
insert into public.restructuring_status_history
  (request_id, from_status, to_status, changed_by, note)
values (%s, %s, %s, %s, %s)
"""

_SELECT_HISTORY = """
select from_status, to_status, changed_by, note, created_at
from public.restructuring_status_history
where request_id = %s
order by created_at, id
"""


def insert_request(conn: Connection, r: NewRestructuringRequest) -> None:
    """Guarda la solicitud en `requested` y registra el alta en el historial."""
    with conn.transaction():
        conn.execute(
            _INSERT,
            (
                r.id,
                r.advisor_id,
                Jsonb(r.request),
                Jsonb(r.chosen_option),
                r.client_requested,
                r.overindebtedness_checked,
            ),
        )
        conn.execute(_INSERT_HISTORY, (r.id, None, "requested", r.advisor_id, r.note))


def fetch_history(conn: Connection, request_id: UUID) -> list[RestructuringChange]:
    """Cambios de estado de la solicitud, del más antiguo al último."""
    rows = conn.execute(_SELECT_HISTORY, (request_id,)).fetchall()
    return [RestructuringChange(*row) for row in rows]


def fetch_request(conn: Connection, request_id: UUID) -> StoredRestructuringRequest:
    """La solicitud con su historial; `RestructuringNotFoundError` si no existe."""
    row = conn.execute(_SELECT, (request_id,)).fetchone()
    if row is None:
        raise RestructuringNotFoundError(f"No existe la solicitud {request_id}.")
    return StoredRestructuringRequest(*row, history=fetch_history(conn, request_id))


def list_requests(
    conn: Connection, advisor_id: UUID | None, limit: int
) -> list[StoredRestructuringRequest]:
    """Las más recientes (sin historial): de un asesor, o todas si `advisor_id` es None."""
    if advisor_id is None:
        rows = conn.execute(_LIST_ALL, (limit,)).fetchall()
    else:
        rows = conn.execute(_LIST_OWN, (advisor_id, limit)).fetchall()
    return [StoredRestructuringRequest(*row) for row in rows]


def change_status(
    conn: Connection,
    request_id: UUID,
    action: RestructuringAction,
    note: str | None = None,
    changed_by: UUID | None = None,
    contract: Contract | None = None,
) -> RestructuringStatus:
    """Aplica la acción y registra el cambio en el historial, en una sola transacción.

    La fila se bloquea (`for update`) para que dos asesores no la cambien a la vez.
    `confirm` necesita el contrato nuevo. Lanza `RestructuringNotFoundError` o
    `InvalidRestructuringTransitionError`.
    """
    with conn.transaction():
        row = conn.execute(_SELECT_FOR_UPDATE, (request_id,)).fetchone()
        if row is None:
            raise RestructuringNotFoundError(f"No existe la solicitud {request_id}.")
        current = row[0]
        target = next_status(current, action)
        if target == "confirmed":
            if contract is None:
                raise ValueError("Confirmar necesita el contrato nuevo")
            conn.execute(_CONFIRM, (contract.number, Jsonb(contract.body), request_id))
        else:
            conn.execute(_UPDATE_STATUS, (target, request_id))
        conn.execute(_INSERT_HISTORY, (request_id, current, target, changed_by, note))
    return target


# ---------------------------------------------------------------------------------
# Acceso desde la API
# ---------------------------------------------------------------------------------


class RestructuringStore(Protocol):
    """Lo que la API necesita de las solicitudes (en los tests, una versión en memoria)."""

    def create(self, r: NewRestructuringRequest) -> StoredRestructuringRequest: ...

    def get(self, request_id: UUID) -> StoredRestructuringRequest: ...

    def recent(self, advisor_id: UUID | None, limit: int) -> list[StoredRestructuringRequest]: ...

    def change(
        self,
        request_id: UUID,
        action: RestructuringAction,
        note: str | None,
        changed_by: UUID | None = None,
        contract: Contract | None = None,
    ) -> StoredRestructuringRequest: ...


class PoolRestructuringStore:
    """Solicitudes en Supabase a través del pool de la API.

    Si Supabase no responde, lanza `RestructuringUnavailableError`.
    """

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._pool.connection() as conn:
                yield conn
        except (OperationalError, PoolTimeout) as e:
            raise RestructuringUnavailableError("Supabase no respondió") from e

    def create(self, r: NewRestructuringRequest) -> StoredRestructuringRequest:
        with self._connection() as conn:
            insert_request(conn, r)
            return fetch_request(conn, r.id)

    def get(self, request_id: UUID) -> StoredRestructuringRequest:
        with self._connection() as conn:
            return fetch_request(conn, request_id)

    def recent(self, advisor_id: UUID | None, limit: int) -> list[StoredRestructuringRequest]:
        with self._connection() as conn:
            return list_requests(conn, advisor_id, limit)

    def change(
        self,
        request_id: UUID,
        action: RestructuringAction,
        note: str | None,
        changed_by: UUID | None = None,
        contract: Contract | None = None,
    ) -> StoredRestructuringRequest:
        with self._connection() as conn:
            change_status(conn, request_id, action, note, changed_by, contract)
            return fetch_request(conn, request_id)
