"""Evaluaciones guardadas: historial, detalle y flujo del plan B.

Historial: `GET /evaluations` (paginado, de la más reciente a la más antigua) y
`GET /evaluations/{id}` (la solicitud y la respuesta guardadas). El asesor ve solo las suyas;
el gerente, todas, o solo las de su región si es gerente regional (`perfiles.region`).

Plan B: ofrecido → aceptado o rechazado → confirmado.

Regla 5 de AGENTS.md: nada se reprograma sin el cliente. El asesor ofrece el plan B con la
simulación, registra si el cliente lo acepta o lo rechaza y, si lo aceptó, lo confirma
después de revisar el sobreendeudamiento. El motor no activa nada solo.

Un solo `POST /evaluations/{id}/plan-b` con la acción en el cuerpo: el frontend usa una
sola llamada y una sola forma de respuesta (con `allowed_actions` para los botones), y
las transiciones válidas quedan en un único lugar.
"""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from psycopg.errors import ForeignKeyViolation
from pydantic import BaseModel, ValidationError

from app.api.auth import CurrentUser, CurrentUserDep, ManagerDep
from app.api.credit_assessment import p_late_light
from app.api.deps import EvaluationStoreDep, PolicyDep
from app.api.responses import FORBIDDEN, Responses, error
from app.config import BusinessPolicy
from app.datasets.demo import DEMO_NOTICE
from app.db.evaluations import (
    EvaluationFilters,
    EvaluationNotFoundError,
    EvaluationStore,
    EvaluationSummary,
    EvaluationsUnavailableError,
    InvalidPlanBTransitionError,
    JsonObject,
    NewEvaluation,
    PlanBState,
    allowed_actions,
)
from app.domain.contract import EnfenStatus
from app.schemas.common import CatalogId
from app.schemas.evaluations import (
    EvaluationAdvisorList,
    EvaluationAdvisorModel,
    EvaluationDetailResponse,
    EvaluationListResponse,
    EvaluationSummaryModel,
    PlanBActionRequest,
    PlanBChangeModel,
    PlanBStateResponse,
)
from app.schemas.schedules import ScheduleRequest, SchedulesResponse

logger = logging.getLogger(__name__)

# 503 ya viene de api/router.py (sin Supabase u OFFLINE_MODE: NO_DATABASE).
_PLAN_B_RESPONSES: Responses = {
    **error(status.HTTP_404_NOT_FOUND, "No existe la evaluación o es de otro asesor"),
    **error(status.HTTP_409_CONFLICT, "La acción no es válida desde el estado actual"),
}

router = APIRouter(
    prefix="/evaluations",
    tags=["evaluations"],
    responses=_PLAN_B_RESPONSES,
)

NO_DATABASE = (
    "El historial y el flujo del plan B necesitan la base de datos y la API está trabajando "
    "sin Supabase (OFFLINE_MODE o sin DATABASE_URL). Los cronogramas se siguen calculando."
)
OLD_CONTRACT = (
    "Esta evaluación se guardó con una versión anterior de la API y su detalle ya no se puede "
    "mostrar completo; el resumen sí está disponible."
)
MAX_PAGE_SIZE = 100
MAX_OFFSET = 100_000
DATABASE_DOWN = "Supabase no respondió: intenta de nuevo en unos segundos."

OVER_INDEBTEDNESS_BEFORE_CONFIRM = (
    "Antes de confirmar, revisa en la central de riesgos (Sentinel, Equifax) si el cliente "
    "sacó créditos en otras entidades desde el desembolso. Si los tiene, hay "
    "sobreendeudamiento: el plan B solo patearía el problema al final y no se confirma."
)
OVER_INDEBTEDNESS_CONFIRMED = (
    "Plan B confirmado. Antes de enviar el contrato nuevo, verifica que revisaste en la "
    "central de riesgos que el cliente no sacó créditos en otras entidades desde el "
    "desembolso (sobreendeudamiento)."
)


# ---------------------------------------------------------------------------------
# Guardar cada evaluación de POST /schedules, sin bloquear la respuesta
# ---------------------------------------------------------------------------------


def record_evaluation(
    background: BackgroundTasks,
    store: EvaluationStore | None,
    payload: ScheduleRequest,
    response: SchedulesResponse,
    enfen_status: EnfenStatus,
    data_notices: list[str],
    advisor_id: UUID | None = None,
) -> None:
    """Agenda el guardado para después de enviar la respuesta; sin base, solo lo anota."""
    evaluation_id = response.evaluation_id
    if store is None or evaluation_id is None:
        logger.info("Sin Supabase: la evaluación no se guarda")
        return
    background.add_task(
        _save_quietly,
        store,
        evaluation_id,
        payload,
        response,
        enfen_status,
        DEMO_NOTICE in data_notices,
        advisor_id,
    )


def _save_quietly(
    store: EvaluationStore,
    evaluation_id: UUID,
    payload: ScheduleRequest,
    response: SchedulesResponse,
    enfen_status: EnfenStatus,
    demo_data: bool,
    advisor_id: UUID | None,
) -> None:
    """Guarda la evaluación; si falla, lo registra en el log (la respuesta ya se envió)."""
    evaluation = NewEvaluation(
        id=evaluation_id,
        business_type_id=payload.business_type,
        zone_id=payload.zone,
        request=payload.model_dump(mode="json"),
        response=response.model_dump(mode="json"),
        compute_time_ms=response.compute_time_ms,
        demo_data=demo_data,
        enfen_status=enfen_status,
        advisor_id=advisor_id,
    )
    try:
        store.save(evaluation)
    except ForeignKeyViolation:
        logger.warning(
            "No se guardó la evaluación %s: el giro %r o la zona %r no están en los catálogos "
            "de Supabase (¿falta cargar business_types y zones?)",
            evaluation.id,
            evaluation.business_type_id,
            evaluation.zone_id,
        )
    except Exception:
        # Guardar nunca rompe nada: la respuesta ya llegó al asesor.
        logger.warning("No se guardó la evaluación %s en Supabase", evaluation.id, exc_info=True)


# ---------------------------------------------------------------------------------
# Flujo del plan B
# ---------------------------------------------------------------------------------


def _require_store(store: EvaluationStoreDep) -> EvaluationStore:
    if store is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=NO_DATABASE)
    return store


RequiredStoreDep = Annotated[EvaluationStore, Depends(_require_store)]


@contextmanager
def _http_errors(evaluation_id: UUID | None) -> Iterator[None]:
    """Traduce los errores de las evaluaciones a 404, 409 y 503."""
    try:
        yield
    except EvaluationNotFoundError as e:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail=f"No existe la evaluación {evaluation_id}. Si se acaba de calcular, puede "
            "que no se haya guardado (Supabase no respondió o faltan los catálogos).",
        ) from e
    except InvalidPlanBTransitionError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(e)) from e
    except EvaluationsUnavailableError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=DATABASE_DOWN) from e


def _response(state: PlanBState) -> PlanBStateResponse:
    reminder = {
        "accepted": OVER_INDEBTEDNESS_BEFORE_CONFIRM,
        "confirmed": OVER_INDEBTEDNESS_CONFIRMED,
    }.get(state.status)
    return PlanBStateResponse(
        evaluation_id=state.evaluation_id,
        status=state.status,
        has_plan_b_offer=state.has_plan_b_offer,
        allowed_actions=allowed_actions(state.status, state.has_plan_b_offer),
        over_indebtedness_reminder=reminder,
        history=[
            PlanBChangeModel(
                from_status=c.from_status,
                to_status=c.to_status,
                changed_by=c.changed_by,
                note=c.note,
                changed_at=c.changed_at,
            )
            for c in state.history
        ],
    )


def _can_see(advisor_id: UUID | None, region: str | None, user: CurrentUser) -> bool:
    """Asesor: sus evaluaciones. Gerente: todas, o solo las de su región si tiene una."""
    if user.is_manager:
        return user.region is None or region == user.region
    return advisor_id is None or advisor_id == user.id


def _check_owner(state: PlanBState, user: CurrentUser) -> None:
    """Un asesor solo ve y cambia sus evaluaciones; un gerente, todas (o las de su región).

    Responde 404 (no 403) para no revelar que la evaluación existe.
    """
    if not _can_see(state.advisor_id, state.region, user):
        raise EvaluationNotFoundError(f"No existe la evaluación {state.evaluation_id}.")


def _scope(user: CurrentUser) -> EvaluationFilters:
    """Lo que el usuario puede listar: asesor, las suyas; gerente regional, su región."""
    if user.is_manager:
        return EvaluationFilters(region=user.region)
    return EvaluationFilters(advisor_id=user.id)


def _summary(e: EvaluationSummary, policy: BusinessPolicy) -> EvaluationSummaryModel:
    p_late = e.p_late_weighted
    return EvaluationSummaryModel(
        id=e.id,
        created_at=e.created_at,
        advisor_id=e.advisor_id,
        advisor_name=e.advisor_name,
        advisor_agency=e.advisor_agency,
        business_type=e.business_type_id,
        business_type_name=e.business_type_name,
        zone=e.zone_id,
        zone_name=e.zone_name,
        region=e.region,
        amount=None if e.amount is None else round(e.amount, 2),
        term_months=e.term_months,
        recommended_kind=e.recommended_kind,
        p_late_weighted=p_late,
        light=None
        if p_late is None
        else p_late_light(p_late, policy.amber_p_late, policy.red_p_late),
        plan_b_status=e.plan_b_status,
        has_plan_b_offer=e.has_plan_b_offer,
        demo_data=e.demo_data,
    )


def _parse[M: BaseModel](model: type[M], data: JsonObject) -> M | None:
    """El JSON guardado con el esquema de hoy; None si se guardó con uno anterior."""
    try:
        return model.model_validate_json(json.dumps(data))
    except ValidationError:
        return None


@router.get("")
def list_evaluations(
    store: RequiredStoreDep,
    user: CurrentUserDep,
    policy: PolicyDep,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
    zone_id: Annotated[CatalogId | None, Query(description="Filtrar una zona")] = None,
    business_type_id: Annotated[CatalogId | None, Query(description="Filtrar un giro")] = None,
    advisor_id: Annotated[
        UUID | None,
        Query(
            description="Filtrar un asesor (solo gerentes; ver GET /evaluations/advisors). Al "
            "asesor no le cambia nada: siempre ve solo las suyas"
        ),
    ] = None,
) -> EvaluationListResponse:
    """Historial de evaluaciones, de la más reciente a la más antigua.

    El asesor ve solo las suyas; el gerente, todas, o solo las de su región si es gerente
    regional, y puede filtrar un asesor con `advisor_id`. Cada fila trae el nombre y la
    agencia del asesor (`advisor_name`, `advisor_agency`, de su perfil), la probabilidad de
    atraso del cronograma recomendado, su semáforo (`light`, con los umbrales de la API) y el
    estado del plan B; el detalle está en `GET /evaluations/{id}`.
    """
    scope = _scope(user)
    filters = EvaluationFilters(
        advisor_id=advisor_id if user.is_manager else scope.advisor_id,
        region=scope.region,
        zone_id=zone_id,
        business_type_id=business_type_id,
        limit=limit,
        offset=offset,
    )
    with _http_errors(None):
        page = store.page(filters)
    return EvaluationListResponse(
        items=[_summary(e, policy) for e in page.items],
        limit=limit,
        offset=offset,
        next_offset=offset + limit if page.has_more else None,
        region=scope.region,
    )


@router.get("/advisors", responses=FORBIDDEN)
def list_advisors(store: RequiredStoreDep, user: ManagerDep) -> EvaluationAdvisorList:
    """Solo gerentes: asesores con evaluaciones guardadas, para filtrar el historial.

    El gerente regional ve solo los que tienen evaluaciones en su región (y cuántas).
    """
    with _http_errors(None):
        advisors = store.advisors(user.region)
    return EvaluationAdvisorList(
        advisors=[
            EvaluationAdvisorModel(id=a.id, name=a.name, agency=a.agency, evaluations=a.evaluations)
            for a in advisors
        ],
        region=user.region,
    )


@router.get("/{evaluation_id}")
def get_evaluation(
    evaluation_id: UUID, store: RequiredStoreDep, user: CurrentUserDep, policy: PolicyDep
) -> EvaluationDetailResponse:
    """La evaluación guardada: la solicitud y la respuesta de `POST /schedules`.

    Con la misma regla que el historial: la de otro asesor (o de otra región, para el
    gerente regional) responde 404.
    """
    with _http_errors(evaluation_id):
        detail = store.detail(evaluation_id)
        if not _can_see(detail.summary.advisor_id, detail.summary.region, user):
            raise EvaluationNotFoundError(f"No existe la evaluación {evaluation_id}.")
    request = _parse(ScheduleRequest, detail.request)
    response = _parse(SchedulesResponse, detail.response)
    return EvaluationDetailResponse(
        summary=_summary(detail.summary, policy),
        request=request,
        response=response,
        notices=[] if request and response else [OLD_CONTRACT],
    )


@router.get("/{evaluation_id}/plan-b")
def get_plan_b(
    evaluation_id: UUID, store: RequiredStoreDep, user: CurrentUserDep
) -> PlanBStateResponse:
    """Estado del plan B de la evaluación, las acciones posibles y su historial."""
    with _http_errors(evaluation_id):
        state = store.plan_b_state(evaluation_id)
        _check_owner(state, user)
        return _response(state)


@router.post("/{evaluation_id}/plan-b")
def change_plan_b(
    evaluation_id: UUID,
    change: PlanBActionRequest,
    store: RequiredStoreDep,
    user: CurrentUserDep,
) -> PlanBStateResponse:
    """Registra una acción del plan B: `offer`, `accept`, `reject`, `confirm` o `revert`.

    Solo `not_offered → offered` (si la evaluación trae oferta de plan B),
    `offered → accepted | rejected`, `accepted → confirmed` y `confirmed → reverted`
    (el cliente ya no quiere el cambio y vuelve el cronograma original; conviene dejar
    el motivo en `note`); lo demás responde 409.
    Con el plan B aceptado o confirmado, la respuesta recuerda revisar el
    sobreendeudamiento.
    """
    with _http_errors(evaluation_id):
        _check_owner(store.plan_b_state(evaluation_id), user)
        return _response(store.change_plan_b(evaluation_id, change.action, change.note, user.id))
