"""Evaluaciones en Supabase: cada `POST /schedules` guardado y el flujo del plan B.

Esquema: supabase/migrations/20261203000003_create_base.sql (`evaluations`) y
20261203000004_plan_b_offer.sql (`plan_b_status` y `plan_b_status_history`).

Regla 5 de AGENTS.md: el plan B se ofrece con la simulación y se aplica solo si el
cliente lo acepta y el asesor lo confirma. El motor no activa nada solo: aquí solo se
registra lo que decidieron el asesor y el cliente. Las transiciones válidas viven en
`TRANSITIONS` y la base las vuelve a comprobar en el historial.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol
from uuid import UUID

from psycopg import Connection, OperationalError
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout

from app.db.pool import Pool
from app.domain.contract import EnfenStatus

PlanBStatus = Literal["not_offered", "offered", "accepted", "rejected", "confirmed", "reverted"]
PlanBAction = Literal["offer", "accept", "reject", "confirm", "revert"]
JsonObject = dict[str, Any]  # cuerpo JSON de la API, tal como se guarda en jsonb

# Acción → (estado desde el que se puede, estado al que lleva).
TRANSITIONS: dict[PlanBAction, tuple[PlanBStatus, PlanBStatus]] = {
    "offer": ("not_offered", "offered"),
    "accept": ("offered", "accepted"),
    "reject": ("offered", "rejected"),
    "confirm": ("accepted", "confirmed"),
    # El cliente ya no quiere el cambio: vuelve el cronograma original (migración 000006).
    "revert": ("confirmed", "reverted"),
}

_STATUS_LABELS: dict[PlanBStatus, str] = {
    "not_offered": "sin ofrecer",
    "offered": "ofrecido",
    "accepted": "aceptado",
    "rejected": "rechazado",
    "confirmed": "confirmado",
    "reverted": "revertido",
}
_ACTION_LABELS: dict[PlanBAction, str] = {
    "offer": "ofrecer",
    "accept": "aceptar",
    "reject": "rechazar",
    "confirm": "confirmar",
    "revert": "revertir",
}


class EvaluationNotFoundError(LookupError):
    """La evaluación no existe (o no llegó a guardarse)."""


class InvalidPlanBTransitionError(ValueError):
    """La acción no vale desde el estado actual del plan B."""


class EvaluationsUnavailableError(RuntimeError):
    """Supabase no respondió."""


@dataclass(frozen=True)
class NewEvaluation:
    """Una evaluación por guardar: la solicitud y la respuesta de `POST /schedules`.

    Si `enfen_status_id` es None, se enlaza con la fila vigente de `enfen_status` solo
    si su estado coincide con `enfen_status` (el que usó el cálculo).
    """

    id: UUID
    business_type_id: str
    zone_id: str
    request: JsonObject
    response: JsonObject
    compute_time_ms: int | None
    demo_data: bool
    enfen_status: EnfenStatus | None = None
    enfen_status_id: int | None = None
    advisor_id: UUID | None = None  # quien evaluó; null solo con AUTH_REQUIRED=false


@dataclass(frozen=True)
class StoredEvaluation:
    id: UUID
    advisor_id: UUID | None
    business_type_id: str
    zone_id: str
    enfen_status_id: int | None
    request: JsonObject
    response: JsonObject
    compute_time_ms: int | None
    demo_data: bool
    plan_b_status: PlanBStatus
    has_plan_b_offer: bool  # la respuesta trae un cronograma con `plan_b`
    created_at: datetime


@dataclass(frozen=True)
class PlanBChange:
    """Una fila del historial: quién, cuándo y de qué estado a cuál."""

    from_status: PlanBStatus
    to_status: PlanBStatus
    changed_by: UUID | None
    note: str | None
    changed_at: datetime


@dataclass(frozen=True)
class PlanBState:
    """Estado vigente del plan B de una evaluación, con su historial (del más antiguo al último)."""

    evaluation_id: UUID
    status: PlanBStatus
    has_plan_b_offer: bool
    history: list[PlanBChange]
    advisor_id: UUID | None = None  # quien hizo la evaluación (para ver solo lo propio)


# ---------------------------------------------------------------------------------
# Transiciones (sin base de datos)
# ---------------------------------------------------------------------------------


def next_plan_b_status(
    current: PlanBStatus, action: PlanBAction, has_plan_b_offer: bool
) -> PlanBStatus:
    """Estado al que lleva la acción; `InvalidPlanBTransitionError` si no vale."""
    source, target = TRANSITIONS[action]
    if current != source:
        raise InvalidPlanBTransitionError(
            f"No se puede {_ACTION_LABELS[action]} el plan B: está "
            f"{_STATUS_LABELS[current]} y solo se puede {_ACTION_LABELS[action]} cuando está "
            f"{_STATUS_LABELS[source]}."
        )
    if action == "offer" and not has_plan_b_offer:
        raise InvalidPlanBTransitionError(
            "Esta evaluación no tiene oferta de plan B (sin disparador ENFEN o zona sin alto "
            "riesgo): no hay nada que ofrecer al cliente."
        )
    return target


def allowed_actions(current: PlanBStatus, has_plan_b_offer: bool) -> list[PlanBAction]:
    """Acciones que el asesor puede hacer ahora (para habilitar los botones)."""
    actions: list[PlanBAction] = []
    for action, (source, _) in TRANSITIONS.items():
        if source == current and (action != "offer" or has_plan_b_offer):
            actions.append(action)
    return actions


# ---------------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------------

_INSERT = """
insert into public.evaluations (
  id, advisor_id, business_type_id, zone_id, enfen_status_id,
  request, response, compute_time_ms, demo_data
)
values (
  %(id)s, %(advisor_id)s, %(business_type_id)s, %(zone_id)s,
  coalesce(
    %(enfen_status_id)s::bigint,
    (select c.id from public.enfen_status_current c where c.status = %(enfen_status)s)
  ),
  %(request)s, %(response)s, %(compute_time_ms)s, %(demo_data)s
)
"""

# `jsonb_path_exists(...)`: la respuesta trae oferta de plan B si algún cronograma tiene
# `plan_b` distinto de null.
_SELECT = """
select id, advisor_id, business_type_id, zone_id, enfen_status_id, request, response,
       compute_time_ms, demo_data, plan_b_status,
       jsonb_path_exists(response, '$.schedules[*] ? (@.plan_b.type() == "object")'),
       created_at
from public.evaluations
where id = %s
"""

_SELECT_FOR_UPDATE = """
select plan_b_status,
       jsonb_path_exists(response, '$.schedules[*] ? (@.plan_b.type() == "object")')
from public.evaluations
where id = %s
for update
"""

_UPDATE_STATUS = "update public.evaluations set plan_b_status = %s where id = %s"

_INSERT_HISTORY = """
insert into public.plan_b_status_history (evaluation_id, from_status, to_status, changed_by, note)
values (%s, %s, %s, %s, %s)
returning created_at
"""

_SELECT_HISTORY = """
select from_status, to_status, changed_by, note, created_at
from public.plan_b_status_history
where evaluation_id = %s
order by created_at, id
"""


def insert_evaluation(conn: Connection, e: NewEvaluation) -> None:
    """Guarda una evaluación; su plan B empieza en `not_offered`."""
    conn.execute(
        _INSERT,
        {
            "id": e.id,
            "advisor_id": e.advisor_id,
            "business_type_id": e.business_type_id,
            "zone_id": e.zone_id,
            "enfen_status_id": e.enfen_status_id,
            "enfen_status": e.enfen_status,
            "request": Jsonb(e.request),
            "response": Jsonb(e.response),
            "compute_time_ms": e.compute_time_ms,
            "demo_data": e.demo_data,
        },
    )


def fetch_evaluation(conn: Connection, evaluation_id: UUID) -> StoredEvaluation | None:
    """La evaluación guardada, o None si no existe."""
    row = conn.execute(_SELECT, (evaluation_id,)).fetchone()
    if row is None:
        return None
    return StoredEvaluation(*row)


def fetch_plan_b_history(conn: Connection, evaluation_id: UUID) -> list[PlanBChange]:
    """Cambios de estado del plan B, del más antiguo al último."""
    rows = conn.execute(_SELECT_HISTORY, (evaluation_id,)).fetchall()
    return [PlanBChange(*row) for row in rows]


def change_plan_b_status(
    conn: Connection,
    evaluation_id: UUID,
    action: PlanBAction,
    note: str | None = None,
    changed_by: UUID | None = None,
) -> PlanBChange:
    """Aplica la acción y registra el cambio en el historial, en una sola transacción.

    La fila se bloquea (`for update`) para que dos asesores no cambien el mismo plan B
    a la vez. Lanza `EvaluationNotFoundError` o `InvalidPlanBTransitionError`.
    """
    with conn.transaction():
        row = conn.execute(_SELECT_FOR_UPDATE, (evaluation_id,)).fetchone()
        if row is None:
            raise EvaluationNotFoundError(f"No existe la evaluación {evaluation_id}.")
        current, has_offer = row
        target = next_plan_b_status(current, action, has_offer)
        conn.execute(_UPDATE_STATUS, (target, evaluation_id))
        inserted = conn.execute(
            _INSERT_HISTORY, (evaluation_id, current, target, changed_by, note)
        ).fetchone()
    assert inserted is not None  # noqa: S101  # insert … returning siempre devuelve la fila
    return PlanBChange(current, target, changed_by, note, inserted[0])


def fetch_plan_b_state(conn: Connection, evaluation_id: UUID) -> PlanBState:
    """Estado vigente del plan B y su historial; `EvaluationNotFoundError` si no existe."""
    evaluation = fetch_evaluation(conn, evaluation_id)
    if evaluation is None:
        raise EvaluationNotFoundError(f"No existe la evaluación {evaluation_id}.")
    return PlanBState(
        evaluation_id=evaluation.id,
        status=evaluation.plan_b_status,
        has_plan_b_offer=evaluation.has_plan_b_offer,
        history=fetch_plan_b_history(conn, evaluation_id),
        advisor_id=evaluation.advisor_id,
    )


# ---------------------------------------------------------------------------------
# Acceso desde la API
# ---------------------------------------------------------------------------------


class EvaluationStore(Protocol):
    """Lo que la API necesita de las evaluaciones (en los tests, una versión en memoria)."""

    def save(self, e: NewEvaluation) -> None: ...

    def plan_b_state(self, evaluation_id: UUID) -> PlanBState: ...

    def change_plan_b(
        self,
        evaluation_id: UUID,
        action: PlanBAction,
        note: str | None,
        changed_by: UUID | None = None,
    ) -> PlanBState: ...


class PoolEvaluationStore:
    """Evaluaciones en Supabase a través del pool de la API.

    Si Supabase no responde, lanza `EvaluationsUnavailableError`; los demás errores de la
    base (p. ej. una FK si los catálogos no están cargados) salen tal cual.
    """

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._pool.connection() as conn:
                yield conn
        except (OperationalError, PoolTimeout) as e:
            raise EvaluationsUnavailableError("Supabase no respondió") from e

    def save(self, e: NewEvaluation) -> None:
        with self._connection() as conn:
            insert_evaluation(conn, e)

    def plan_b_state(self, evaluation_id: UUID) -> PlanBState:
        with self._connection() as conn:
            return fetch_plan_b_state(conn, evaluation_id)

    def change_plan_b(
        self,
        evaluation_id: UUID,
        action: PlanBAction,
        note: str | None,
        changed_by: UUID | None = None,
    ) -> PlanBState:
        with self._connection() as conn:
            change_plan_b_status(conn, evaluation_id, action, note, changed_by)
            return fetch_plan_b_state(conn, evaluation_id)
