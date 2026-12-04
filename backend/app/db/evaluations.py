"""Evaluaciones en Supabase: cada `POST /schedules` guardado, su historial y el plan B.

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
    zone_region: str | None = None  # región de la zona (para el gerente regional)


@dataclass(frozen=True)
class EvaluationFilters:
    """Qué evaluaciones listar: el alcance del usuario, los filtros y la página.

    `advisor_id` y `region` los pone la API según quién pregunta (asesor: las suyas;
    gerente regional: su región); `zone_id` y `business_type_id` son filtros opcionales.
    """

    advisor_id: UUID | None = None
    region: str | None = None
    zone_id: str | None = None
    business_type_id: str | None = None
    evaluation_id: UUID | None = None
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True)
class EvaluationSummary:
    """Una fila del historial: lo justo para listar sin traer los cronogramas."""

    id: UUID
    created_at: datetime
    advisor_id: UUID | None
    business_type_id: str
    business_type_name: str
    zone_id: str
    zone_name: str
    region: str
    amount: float | None
    term_months: int | None
    recommended_kind: Literal["fixed", "seasonal", "seasonal_plan_b"]
    p_late_weighted: float | None  # del cronograma recomendado
    plan_b_status: PlanBStatus
    has_plan_b_offer: bool
    demo_data: bool
    # Del perfil del asesor (`perfiles.nombre` y `agencia`): personal de la Caja, no del
    # cliente. Se muestra al gerente, pero nunca va al LLM. None sin perfil o sin nombre.
    advisor_name: str | None = None
    advisor_agency: str | None = None


@dataclass(frozen=True)
class EvaluationAdvisor:
    """Un asesor con evaluaciones a la vista del gerente (para filtrar el historial)."""

    id: UUID
    name: str | None
    agency: str | None
    evaluations: int


@dataclass(frozen=True)
class EvaluationPage:
    """Una página del historial, de la más reciente a la más antigua."""

    items: list[EvaluationSummary]
    has_more: bool


@dataclass(frozen=True)
class EvaluationDetail:
    """Una evaluación guardada: su resumen y la solicitud y la respuesta tal como se guardaron."""

    summary: EvaluationSummary
    request: JsonObject
    response: JsonObject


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
    region: str | None = None  # región de la zona evaluada (para el gerente regional)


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
select e.id, e.advisor_id, e.business_type_id, e.zone_id, e.enfen_status_id, e.request,
       e.response, e.compute_time_ms, e.demo_data, e.plan_b_status,
       jsonb_path_exists(e.response, '$.schedules[*] ? (@.plan_b.type() == "object")'),
       e.created_at, z.region
from public.evaluations e
left join public.zones z on z.id = e.zone_id
where e.id = %s
"""

# Historial: el nombre y la agencia del asesor salen de `perfiles` (left join: sin perfil o
# sin nombre, null). La API se conecta directo a Postgres (sin RLS), así que puede leerlos.
# El cronograma recomendado es el que guardó la API en el resumen del asesor
# (`summary.recommended_schedule`, puede ser `fixed`); en evaluaciones sin resumen,
# `seasonal_plan_b` si trae oferta de plan B y, si no, `seasonal`. Monto y plazo salen de la
# solicitud guardada.
# Se pide una fila de más para saber si hay otra página.
_LIST = """
select e.id, e.created_at, e.advisor_id, e.business_type_id, b.name, e.zone_id, z.name,
       z.region,
       case when jsonb_typeof(e.request -> 'amount') = 'number'
            then (e.request ->> 'amount')::float8 end,
       case when jsonb_typeof(e.request -> 'term_months') = 'number'
            then (e.request ->> 'term_months')::float8::integer end,
       rec.kind,
       (select case when jsonb_typeof(s -> 'p_late_weighted') = 'number'
                    then (s ->> 'p_late_weighted')::float8 end
        from jsonb_array_elements(
               case when jsonb_typeof(e.response -> 'schedules') = 'array'
                    then e.response -> 'schedules' else '[]'::jsonb end
             ) s
        where s ->> 'kind' = rec.kind
        limit 1),
       e.plan_b_status, offer.has_offer, e.demo_data,
       nullif(btrim(p.nombre), ''), nullif(btrim(p.agencia), '')
from public.evaluations e
join public.zones z on z.id = e.zone_id
join public.business_types b on b.id = e.business_type_id
left join public.perfiles p on p.id = e.advisor_id
cross join lateral (
  select jsonb_path_exists(e.response, '$.schedules[*] ? (@.plan_b.type() == "object")')
         as has_offer
) offer
cross join lateral (
  select case
           when e.response -> 'summary' ->> 'recommended_schedule'
                in ('fixed', 'seasonal', 'seasonal_plan_b')
             then e.response -> 'summary' ->> 'recommended_schedule'
           when offer.has_offer then 'seasonal_plan_b'
           else 'seasonal'
         end as kind
) rec
where (%(advisor_id)s::uuid is null or e.advisor_id = %(advisor_id)s::uuid)
  and (%(region)s::text is null or z.region = %(region)s::text)
  and (%(zone_id)s::text is null or e.zone_id = %(zone_id)s::text)
  and (%(business_type_id)s::text is null or e.business_type_id = %(business_type_id)s::text)
  and (%(evaluation_id)s::uuid is null or e.id = %(evaluation_id)s::uuid)
order by e.created_at desc, e.id desc
limit %(limit)s offset %(offset)s
"""

# Asesores con evaluaciones (para el filtro del gerente); el regional, solo los de su región.
_ADVISORS = """
select e.advisor_id, nullif(btrim(p.nombre), ''), nullif(btrim(p.agencia), ''), count(*)
from public.evaluations e
join public.zones z on z.id = e.zone_id
left join public.perfiles p on p.id = e.advisor_id
where e.advisor_id is not null
  and (%(region)s::text is null or z.region = %(region)s::text)
group by 1, 2, 3
order by 2 nulls last, 1
"""

_SELECT_PAYLOADS = "select request, response from public.evaluations where id = %s"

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


def list_evaluations(conn: Connection, filters: EvaluationFilters) -> EvaluationPage:
    """Una página del historial con los filtros dados, de la más reciente a la más antigua."""
    rows = conn.execute(
        _LIST,
        {
            "advisor_id": filters.advisor_id,
            "region": filters.region,
            "zone_id": filters.zone_id,
            "business_type_id": filters.business_type_id,
            "evaluation_id": filters.evaluation_id,
            "limit": filters.limit + 1,
            "offset": filters.offset,
        },
    ).fetchall()
    items = [EvaluationSummary(*row) for row in rows[: filters.limit]]
    return EvaluationPage(items=items, has_more=len(rows) > filters.limit)


def list_advisors(conn: Connection, region: str | None = None) -> list[EvaluationAdvisor]:
    """Asesores con evaluaciones guardadas, por nombre (los sin nombre al final).

    Con `region`, solo cuenta las evaluaciones de zonas de esa región (gerente regional).
    """
    rows = conn.execute(_ADVISORS, {"region": region}).fetchall()
    return [EvaluationAdvisor(*row) for row in rows]


def fetch_evaluation_detail(conn: Connection, evaluation_id: UUID) -> EvaluationDetail:
    """Resumen, solicitud y respuesta guardadas; `EvaluationNotFoundError` si no existe."""
    page = list_evaluations(conn, EvaluationFilters(evaluation_id=evaluation_id, limit=1))
    row = conn.execute(_SELECT_PAYLOADS, (evaluation_id,)).fetchone()
    if not page.items or row is None:
        raise EvaluationNotFoundError(f"No existe la evaluación {evaluation_id}.")
    return EvaluationDetail(summary=page.items[0], request=row[0], response=row[1])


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
        region=evaluation.zone_region,
    )


# ---------------------------------------------------------------------------------
# Acceso desde la API
# ---------------------------------------------------------------------------------


class EvaluationStore(Protocol):
    """Lo que la API necesita de las evaluaciones (en los tests, una versión en memoria)."""

    def save(self, e: NewEvaluation) -> None: ...

    def plan_b_state(self, evaluation_id: UUID) -> PlanBState: ...

    def page(self, filters: EvaluationFilters) -> EvaluationPage: ...

    def detail(self, evaluation_id: UUID) -> EvaluationDetail: ...

    def advisors(self, region: str | None = None) -> list[EvaluationAdvisor]: ...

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

    def page(self, filters: EvaluationFilters) -> EvaluationPage:
        with self._connection() as conn:
            return list_evaluations(conn, filters)

    def detail(self, evaluation_id: UUID) -> EvaluationDetail:
        with self._connection() as conn:
            return fetch_evaluation_detail(conn, evaluation_id)

    def advisors(self, region: str | None = None) -> list[EvaluationAdvisor]:
        with self._connection() as conn:
            return list_advisors(conn, region)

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
