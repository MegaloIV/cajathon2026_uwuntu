"""Evaluaciones guardadas y flujo del plan B: ofrecido → aceptado o rechazado → confirmado.

Regla 5 de AGENTS.md: nada se reprograma sin el cliente. El asesor ofrece el plan B con la
simulación, registra si el cliente lo acepta o lo rechaza y, si lo aceptó, lo confirma
después de revisar el sobreendeudamiento. El motor no activa nada solo.

Un solo `POST /evaluations/{id}/plan-b` con la acción en el cuerpo: el frontend usa una
sola llamada y una sola forma de respuesta (con `allowed_actions` para los botones), y
las transiciones válidas quedan en un único lugar.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from psycopg.errors import ForeignKeyViolation

from app.api.auth import CurrentUser, CurrentUserDep
from app.api.deps import EvaluationStoreDep
from app.api.responses import Responses, error
from app.datasets.demo import DEMO_NOTICE
from app.db.evaluations import (
    EvaluationNotFoundError,
    EvaluationStore,
    EvaluationsUnavailableError,
    InvalidPlanBTransitionError,
    NewEvaluation,
    PlanBState,
    allowed_actions,
)
from app.domain.contract import EnfenStatus
from app.schemas.evaluations import PlanBActionRequest, PlanBChangeModel, PlanBStateResponse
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
    "El flujo del plan B necesita la base de datos y la API está trabajando sin Supabase "
    "(OFFLINE_MODE o sin DATABASE_URL). Los cronogramas se siguen calculando."
)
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
def _http_errors(evaluation_id: UUID) -> Iterator[None]:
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


def _check_owner(state: PlanBState, user: CurrentUser) -> None:
    """Un analista solo ve y cambia sus evaluaciones; supervisores y gerentes, todas.

    Responde 404 (no 403) para no revelar que la evaluación existe.
    """
    if user.is_manager or state.advisor_id is None or state.advisor_id == user.id:
        return
    raise EvaluationNotFoundError(f"No existe la evaluación {state.evaluation_id}.")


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
