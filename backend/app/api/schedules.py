"""Funcionalidad crítica: los 3 cronogramas con su riesgo y su explicación."""

from time import perf_counter
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.agent.committee import CommitteeFacts, build_facts, committee_report
from app.agent.cycle import BusinessCycle, business_cycle, evaluation_date, phases, today_in_lima
from app.agent.deps import LLMDep
from app.agent.explanation import PlanBOffer, ScheduleToExplain, explain_for_client
from app.api.auth import CurrentUserDep
from app.api.deps import (
    CatalogDep,
    ContextDep,
    DataNoticesDep,
    EnfenDep,
    EvaluationStoreDep,
    ParametersDep,
    ZoneActivityDep,
)
from app.api.evaluations import record_evaluation
from app.api.responses import UNPROCESSABLE
from app.datasets.context import LoadedData
from app.datasets.zone_activity import ZoneActivity
from app.domain.cash_flow import expected_surplus
from app.domain.contract import SCENARIOS, DataContext, LoanRequest, Parameters, ScheduleResult
from app.domain.engine import generate_schedules
from app.domain.season import client_seasonality, monthly_factors, zone_season_weight
from app.schemas.schedules import (
    BusinessCycleModel,
    CapacityMonthModel,
    CommitteeReportRequest,
    CommitteeReportResponse,
    ExplanationRequest,
    ExplanationResponse,
    ScheduleRequest,
    SchedulesResponse,
)

router = APIRouter(
    prefix="/schedules",
    tags=["schedules"],
    responses=UNPROCESSABLE,
)


def _business_cycle(request: LoanRequest, ctx: DataContext) -> BusinessCycle:
    """Fase del ciclo desde la evaluación, con la misma curva de 12 meses que usa el motor."""
    season = client_seasonality(request.business_type, request.zone, ctx)
    factors = monthly_factors(request.profile, season)
    when = evaluation_date(request.profile.evaluation_month, today_in_lima())
    return business_cycle(factors, when)


def _cycle(request: LoanRequest, ctx: DataContext) -> BusinessCycleModel:
    return BusinessCycleModel.model_validate(_business_cycle(request, ctx), from_attributes=True)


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
    try:
        request = payload.to_domain()
        result = generate_schedules(request, enfen_status, ctx, p)
        cycle = _cycle(request, ctx)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    elapsed_ms = round((perf_counter() - started) * 1000)
    evaluation_id = uuid4() if evaluations is not None else None
    response = SchedulesResponse.from_domain(result, elapsed_ms, data_notices, evaluation_id, cycle)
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


def _zone_main_activity(
    zone: str, zone_activity: dict[str, ZoneActivity], catalog: LoadedData
) -> tuple[str, float] | None:
    """Nombre y participación de la actividad principal, solo si la zona es confiable."""
    activity = zone_activity.get(zone)
    if activity is None or not activity.reliable or activity.main_business_type is None:
        return None
    names = {b.id: b.name for b in catalog.business_types}
    return names.get(activity.main_business_type, activity.main_business_type), activity.main_share


def _committee_facts(
    payload: CommitteeReportRequest,
    ctx: DataContext,
    catalog: LoadedData,
    zone_activity: dict[str, ZoneActivity],
    enfen_source: str,
    result: ScheduleResult,
    p: Parameters,
) -> CommitteeFacts:
    """Las cifras del sustento: motor, catálogos y actividad de la zona."""
    request = payload.to_domain()
    business = next((b for b in catalog.business_types if b.id == request.business_type), None)
    zone = next((z for z in catalog.zones if z.id == request.zone), None)
    if business is None or zone is None:
        raise ValueError("Giro o zona fuera del catálogo: ver /catalogs")
    season = client_seasonality(request.business_type, request.zone, ctx)
    factors = monthly_factors(request.profile, season)
    return build_facts(
        request=request,
        result=result,
        chosen=payload.chosen_schedule,
        cycle=business_cycle(
            factors, evaluation_date(request.profile.evaluation_month, today_in_lima())
        ),
        cycle_phases={m + 1: phase for m, phase in enumerate(phases(factors))},
        normal_surplus=expected_surplus(request, ctx)[SCENARIOS.index("normal")],
        surplus_alpha=p.surplus_alpha,
        business_type=business.name,
        sector=business.sector,
        zone=zone.name,
        province=zone.province,
        zone_exposure=zone.exposure,
        main_activity=_zone_main_activity(request.zone, zone_activity, catalog),
        enfen_source=enfen_source,
        is_demo=catalog.is_demo,
        zone_season_weight=zone_season_weight(ctx.zone_season.get(request.zone)),
        has_other_supplier=ctx.supplier_business_type.get(
            request.business_type, request.business_type
        )
        != request.business_type,
    )


@router.post("/committee-report")
def committee_report_for(
    payload: CommitteeReportRequest,
    ctx: ContextDep,
    catalog: CatalogDep,
    zone_activity: ZoneActivityDep,
    enfen: EnfenDep,
    p: ParametersDep,
    llm: LLMDep,
) -> CommitteeReportResponse:
    """Sustento para el comité de créditos del cronograma que propone el asesor.

    Recalcula los cronogramas con la misma solicitud de `POST /schedules` y junta las
    cifras del motor: perfil y fuentes, fase del ciclo, cuota máxima de cada mes y la
    comparación con la cuota fija. El LLM solo redacta; sin LLM sale de una plantilla.
    """
    current = enfen.current()
    try:
        result = generate_schedules(payload.to_domain(), current.status, ctx, p)
        facts = _committee_facts(payload, ctx, catalog, zone_activity, current.source, result, p)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    text, origin = committee_report(llm, facts)
    return CommitteeReportResponse(
        text=text,
        origin=origin,
        chosen_schedule=facts.chosen.kind,
        cycle=BusinessCycleModel.model_validate(facts.cycle, from_attributes=True),
        capacity=[
            CapacityMonthModel.model_validate(c, from_attributes=True) for c in facts.capacity
        ],
        zone_main_activity=facts.zone_main_activity,
        sources=facts.sources,
    )
