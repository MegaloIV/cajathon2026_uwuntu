"""Funcionalidad crítica: los 3 cronogramas con su riesgo y su explicación."""

from datetime import datetime
from time import perf_counter
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.agent.cycle import business_cycle
from app.agent.deps import LLMDep
from app.agent.explanation import PlanBOffer, ScheduleToExplain, explain_for_client
from app.api.auth import CurrentUserDep
from app.api.deps import ContextDep, DataNoticesDep, EnfenDep, EvaluationStoreDep, ParametersDep
from app.api.evaluations import record_evaluation
from app.domain.contract import DataContext, LoanRequest
from app.domain.engine import generate_schedules
from app.domain.season import monthly_factors
from app.schemas.schedules import (
    BusinessCycleModel,
    ExplanationRequest,
    ExplanationResponse,
    ScheduleRequest,
    SchedulesResponse,
)

_LIMA = ZoneInfo("America/Lima")

router = APIRouter(prefix="/schedules", tags=["schedules"])


def _cycle(request: LoanRequest, ctx: DataContext) -> BusinessCycleModel:
    """Fase del ciclo desde hoy, con la misma curva de 12 meses que usa el motor."""
    factors = monthly_factors(request.profile, ctx.seasonality[request.business_type])
    cycle = business_cycle(factors, datetime.now(tz=_LIMA).date())
    return BusinessCycleModel.model_validate(cycle, from_attributes=True)


@router.post("")
def calculate_schedules(
    payload: ScheduleRequest,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    data_notices: DataNoticesDep,
    evaluations: EvaluationStoreDep,
    background: BackgroundTasks,
    user: CurrentUserDep,
) -> SchedulesResponse:
    """Fijo, estacional y estacional + plan B, con P(atraso) por escenario y VP para la Caja.

    Usa el motor real con el estado ENFEN vigente. Mientras el contexto sea de
    demostración, los giros y zonas válidos son los de `/catalogs`. La evaluación se
    guarda en Supabase después de responder (`evaluation_id`); si falla, solo queda en
    el log. `cycle` dice en qué parte de su ciclo está el negocio hoy y cómo sigue.
    """
    started = perf_counter()
    enfen_status = enfen.current().status
    request = payload.to_domain()
    try:
        result = generate_schedules(request, enfen_status, ctx, p)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    elapsed_ms = round((perf_counter() - started) * 1000)
    evaluation_id = uuid4() if evaluations is not None else None
    response = SchedulesResponse.from_domain(
        result, elapsed_ms, data_notices, evaluation_id, _cycle(request, ctx)
    )
    record_evaluation(
        background, evaluations, payload, response, enfen_status, data_notices, user.id
    )
    return response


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
