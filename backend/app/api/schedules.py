"""Funcionalidad crítica: los 3 cronogramas con su riesgo y su explicación."""

from time import perf_counter

from fastapi import APIRouter, HTTPException, status

from app.agent.template import explain
from app.api.deps import ContextDep, DataNoticesDep, EnfenDep, ParametersDep
from app.domain.engine import generate_schedules
from app.schemas.schedules import (
    ExplanationRequest,
    ExplanationResponse,
    ScheduleRequest,
    SchedulesResponse,
)

router = APIRouter(prefix="/schedules", tags=["schedules"])


@router.post("")
def calculate_schedules(
    payload: ScheduleRequest,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    data_notices: DataNoticesDep,
) -> SchedulesResponse:
    """Fijo, estacional y estacional + plan B, con P(atraso) por escenario y VP para la Caja.

    Usa el motor real con el estado ENFEN vigente. Mientras el contexto sea de
    demostración, los giros y zonas válidos son los de `/catalogs`.
    """
    started = perf_counter()
    try:
        result = generate_schedules(payload.to_domain(), enfen.current().status, ctx, p)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    elapsed_ms = round((perf_counter() - started) * 1000)
    return SchedulesResponse.from_domain(result, elapsed_ms, data_notices)


@router.post("/explanation")
def explain_schedule(payload: ExplanationRequest) -> ExplanationResponse:
    """Explicación en lenguaje simple del cronograma elegido.

    Por ahora por plantilla; con el LLM conectado, la plantilla queda como respaldo.
    """
    c = payload.schedule
    try:
        text = explain(
            kind=c.kind,
            installments=[(q.month, q.amount) for q in c.installments],
            grace_months=c.grace_period.months if c.grace_period else [],
            partial_grace=bool(c.grace_period and c.grace_period.kind == "partial"),
            plan_b_months=c.plan_b.activatable_months if c.plan_b else [],
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return ExplanationResponse(text=text, origin="template")
