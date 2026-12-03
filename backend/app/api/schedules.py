"""Funcionalidad crítica: los 3 cronogramas con su riesgo y su explicación."""

from time import perf_counter

from fastapi import APIRouter, HTTPException, status

from app.agent.deps import LLMDep
from app.agent.explanation import PlanBOffer, ScheduleToExplain, explain_for_client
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
def explain_schedule(payload: ExplanationRequest, llm: LLMDep) -> ExplanationResponse:
    """Explicación en lenguaje simple del cronograma elegido, para el cliente.

    Con el LLM configurado, `origin: "llm"`; sin LLM o si falla, la plantilla
    (`origin: "template"`). Nunca falla por el LLM.
    """
    c = payload.schedule
    p = c.plan_b
    schedule = ScheduleToExplain(
        kind=c.kind,
        installments=[(q.month, q.amount, q.interest_only) for q in c.installments],
        client_total_cost=c.client_total_cost,
        grace_kind=c.grace_period.kind if c.grace_period else None,
        grace_months=c.grace_period.months if c.grace_period else [],
        plan_b=PlanBOffer(
            trigger=p.trigger,
            activatable_months=p.activatable_months,
            minimum_installment=p.minimum_installment,
            recovery_months=p.recovery_months,
            installments_if_accepted=[(q.month, q.amount) for q in p.installments_if_accepted],
        )
        if p
        else None,
    )
    try:
        text, origin = explain_for_client(llm, schedule)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return ExplanationResponse(text=text, origin=origin)
