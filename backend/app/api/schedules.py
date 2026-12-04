"""Funcionalidad crítica: los 3 cronogramas con su riesgo y su explicación."""

import copy
import json
from collections.abc import Callable, Hashable, Iterator
from dataclasses import asdict
from datetime import date
from time import perf_counter
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from fastapi.responses import StreamingResponse

from app.agent.committee import CommitteeFacts, ReportOrigin, build_facts, committee_report
from app.agent.cycle import BusinessCycle, business_cycle, evaluation_date, phases, today_in_lima
from app.agent.deps import LLMDep
from app.agent.explanation import PlanBOffer, ScheduleToExplain, explain_for_client
from app.agent.llm import LLM
from app.agent.streaming import TextDone, TextEvent, committee_events, explanation_events
from app.api.auth import CurrentUserDep
from app.api.cache import ResultCache
from app.api.credit_assessment import assess, bureau_for_committee, events_for_committee
from app.api.deps import (
    CatalogDep,
    ContextDep,
    DataNoticesDep,
    EnfenDep,
    EngineCacheDep,
    EvaluationStoreDep,
    ParametersDep,
    PolicyDep,
    RainConfirmationsDep,
    ReportCacheDep,
    ZoneActivityDep,
)
from app.api.evaluations import record_evaluation
from app.api.rain import rain_model, rain_notice, rain_summary
from app.api.responses import UNPROCESSABLE
from app.api.sse import (
    EVENT_STREAM_RESPONSES,
    event_stream,
    sse,
    text_sse,
)
from app.datasets.context import LoadedData
from app.datasets.zone_activity import ZoneActivity
from app.datasets.zone_rainfall_current import RainConfirmation, rain_for
from app.db.enfen import CurrentEnfenStatus
from app.domain.cash_flow import expected_surplus
from app.domain.contract import (
    SCENARIOS,
    DataContext,
    EnfenStatus,
    LoanRequest,
    Parameters,
    ScheduleResult,
)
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


def _request_key(request: LoanRequest) -> str:
    """La solicitud ya normalizada (la de dominio), como texto estable para usar de llave."""
    return json.dumps(asdict(request), sort_keys=True, default=str)


def _cached_schedules(
    cache: ResultCache[ScheduleResult],
    request: LoanRequest,
    status: EnfenStatus,
    version: int,
    ctx: DataContext,
    p: Parameters,
) -> ScheduleResult:
    """Los cronogramas del motor; si la misma solicitud ya se calculó, se reutilizan.

    El motor es determinista (misma semilla), así que repetir el cálculo da lo mismo. La llave
    lleva el estado ENFEN y su versión, y los parámetros. Se devuelve una copia: nadie puede
    alterar lo guardado. `ValueError` (solicitud inválida) sube sin guardarse.
    """
    key = (_request_key(request), status, version, p)
    return copy.deepcopy(
        cache.get_or_compute(key, lambda: generate_schedules(request, status, ctx, p))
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
    policy: PolicyDep,
    data_notices: DataNoticesDep,
    rain: RainConfirmationsDep,
    evaluations: EvaluationStoreDep,
    background: BackgroundTasks,
    user: CurrentUserDep,
    engine_cache: EngineCacheDep,
) -> SchedulesResponse:
    """Fijo, estacional y estacional + plan B, con P(atraso) por escenario y VP para la Caja.

    Usa el motor real con el estado ENFEN vigente. Mientras el contexto sea de
    demostración, los giros y zonas válidos son los de `/catalogs`. La evaluación se
    guarda en Supabase después de responder (`evaluation_id`); si falla, solo queda en
    el log. `cycle` dice en qué parte de su ciclo está el negocio hoy y cómo sigue. Si hay
    plan B y la zona tiene lluvia de la temporada (CHIRPS), `plan_b.rain_confirmation` la
    muestra: es solo informativa y no cambia ninguna cifra. Los `expected_events` bajan el
    ingreso del negocio en sus meses antes de simular; `credit_bureau` sube la alerta temprana.
    `summary` es la vista simple del asesor: semáforo, una frase y la cuota recomendada.
    """
    started = perf_counter()
    current, version = enfen.current_with_version()
    enfen_status = current.status
    try:
        request = payload.to_domain()
        assessment = assess(
            payload, _cached_schedules(engine_cache, request, enfen_status, version, ctx, p), policy
        )
        result = assessment.result
        cycle = _cycle(request, ctx)
        signal = rain_for(rain, request.zone, today_in_lima())
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    elapsed_ms = round((perf_counter() - started) * 1000)
    evaluation_id = uuid4() if evaluations is not None else None
    has_plan_b = any(s.plan_b is not None for s in result.schedules)
    notice = rain_notice(signal) if has_plan_b else None
    response = SchedulesResponse.from_domain(
        result,
        elapsed_ms,
        [*assessment.notices, *data_notices, *([notice] if notice else [])],
        evaluation_id,
        cycle,
        rain_model(signal),
        assessment.warning_reasons,
        assessment.summary,
        assessment.lights,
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
    try:
        text, origin = explain_for_client(llm, _schedule_to_explain(payload))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return ExplanationResponse(text=text, origin=origin)


@router.post(
    "/explanation/stream",
    response_class=StreamingResponse,
    responses=EVENT_STREAM_RESPONSES,
)
def explain_schedule_stream(payload: ExplanationRequest, llm: LLMDep) -> StreamingResponse:
    """La misma explicación de `POST /schedules/explanation`, a medida que el LLM la escribe.

    Eventos SSE: `delta` (un trozo más), `replace` (la plantilla reemplaza todo lo recibido:
    sin LLM, si falla o si su texto presenta el plan B como automático) y `done` con el texto
    definitivo y `origin`. Un cronograma inválido responde 422 antes de abrir el stream.
    """
    try:
        events = explanation_events(llm, _schedule_to_explain(payload))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return event_stream(text_sse(events))


def _schedule_to_explain(payload: ExplanationRequest) -> ScheduleToExplain:
    """El cronograma del cuerpo, con solo lo que necesita la explicación."""
    c = payload.schedule
    p = c.plan_b
    return ScheduleToExplain(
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
    rain: RainConfirmation | None = None,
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
        rain_signal=rain_summary(rain),
        credit_bureau=bureau_for_committee(payload.credit_bureau),
        income_events=events_for_committee(payload),
    )


def _committee_response(
    payload: CommitteeReportRequest,
    ctx: DataContext,
    catalog: LoadedData,
    zone_activity: dict[str, ZoneActivity],
    signal: RainConfirmation | None,
    source: str,
    result: ScheduleResult,
    p: Parameters,
    llm: LLM | None,
) -> CommitteeReportResponse:
    """Junta las cifras del motor y redacta el sustento (LLM o plantilla)."""
    facts = _committee_facts(payload, ctx, catalog, zone_activity, source, result, p, signal)
    text, origin = committee_report(llm, facts)
    return _report_response(facts, text, origin)


def _report_response(
    facts: CommitteeFacts, text: str, origin: ReportOrigin
) -> CommitteeReportResponse:
    """El sustento con sus cifras, listo para responder o guardar en la caché."""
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


@router.post("/committee-report")
def committee_report_for(
    payload: CommitteeReportRequest,
    ctx: ContextDep,
    catalog: CatalogDep,
    zone_activity: ZoneActivityDep,
    rain: RainConfirmationsDep,
    enfen: EnfenDep,
    p: ParametersDep,
    llm: LLMDep,
    engine_cache: EngineCacheDep,
    report_cache: ReportCacheDep,
) -> CommitteeReportResponse:
    """Sustento para el comité de créditos del cronograma que propone el asesor.

    Usa los cronogramas de la misma solicitud de `POST /schedules` (si ya se calcularon, no
    se recalculan) y junta las cifras del motor: perfil y fuentes, fase del ciclo, cuota
    máxima de cada mes y la comparación con la cuota fija. El LLM solo redacta; sin LLM sale
    de una plantilla. Una misma solicitud con el mismo ENFEN repite el sustento guardado, sin
    volver a llamar al LLM; el texto de plantilla por una falla del LLM no se guarda.
    """
    current, version = enfen.current_with_version()
    try:
        request = payload.to_domain()
        today = today_in_lima()
        signal = rain_for(rain, payload.zone, today)
        key = _report_key(
            payload, request, current, version, p, today, signal, zone_activity, catalog
        )

        def compute() -> CommitteeReportResponse:
            result = assess(
                payload, _cached_schedules(engine_cache, request, current.status, version, ctx, p)
            ).result
            return _committee_response(
                payload, ctx, catalog, zone_activity, signal, current.source, result, p, llm
            )

        return report_cache.get_or_compute(
            key, compute, should_store=lambda r: llm is None or r.origin == "llm"
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e


@router.post(
    "/committee-report/stream",
    response_class=StreamingResponse,
    responses=EVENT_STREAM_RESPONSES,
)
def committee_report_stream(
    payload: CommitteeReportRequest,
    ctx: ContextDep,
    catalog: CatalogDep,
    zone_activity: ZoneActivityDep,
    rain: RainConfirmationsDep,
    enfen: EnfenDep,
    p: ParametersDep,
    llm: LLMDep,
    engine_cache: EngineCacheDep,
    report_cache: ReportCacheDep,
) -> StreamingResponse:
    """El sustento de `POST /schedules/committee-report`, a medida que el LLM lo escribe.

    Eventos SSE: primero `facts` (todo lo del sustento menos `text` y `origin`), después
    `delta` (un trozo más del texto), `replace` (la plantilla reemplaza todo lo recibido: sin
    LLM, si falla o si presenta el plan B como automático) y al final `done` con el texto
    definitivo y `origin`. Comparte la caché con el endpoint sin streaming: si el sustento ya
    estaba guardado, el texto llega en un solo `delta`. Datos inválidos responden 422 antes de
    abrir el stream.
    """
    current, version = enfen.current_with_version()
    try:
        request = payload.to_domain()
        today = today_in_lima()
        signal = rain_for(rain, payload.zone, today)
        key = _report_key(
            payload, request, current, version, p, today, signal, zone_activity, catalog
        )
        cached = report_cache.get(key)
        if cached is not None:
            return event_stream(_cached_report_sse(cached))
        result = assess(
            payload, _cached_schedules(engine_cache, request, current.status, version, ctx, p)
        ).result
        facts = _committee_facts(
            payload, ctx, catalog, zone_activity, current.source, result, p, signal
        )
        events = committee_events(llm, facts)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e

    def store(done: TextDone) -> None:
        # Como en el endpoint sin streaming: la plantilla por una falla del LLM no se guarda.
        if llm is None or done.origin == "llm":
            report_cache.put(key, _report_response(facts, done.text, done.origin))

    return event_stream(_report_sse(_report_response(facts, "", "template"), events, store))


def _report_key(
    payload: CommitteeReportRequest,
    request: LoanRequest,
    current: CurrentEnfenStatus,
    version: int,
    p: Parameters,
    today: date,
    signal: RainConfirmation | None,
    zone_activity: dict[str, ZoneActivity],
    catalog: LoadedData,
) -> Hashable:
    """Llave del sustento en la caché: todo lo que lo cambia.

    El contexto y los catálogos no cambian tras el arranque, y los de la zona entran por lo
    que muestran. El récord no entra al motor pero sí al sustento (los eventos ya van en
    `request` como `income_adjustments`).
    """
    return (
        _request_key(request),
        payload.chosen_schedule,
        current,
        version,
        p,
        today,
        signal,
        _zone_main_activity(request.zone, zone_activity, catalog),
        bureau_for_committee(payload.credit_bureau),
    )


def _report_facts_sse(report: CommitteeReportResponse) -> bytes:
    """El evento `facts`: todo el sustento menos el texto y su origen."""
    return sse("facts", report.model_dump(mode="json", exclude={"text", "origin"}))


def _cached_report_sse(report: CommitteeReportResponse) -> Iterator[bytes]:
    """Un sustento ya guardado: las cifras y el texto de una sola vez."""
    yield _report_facts_sse(report)
    yield sse("delta", {"text": report.text})
    yield sse("done", {"text": report.text, "origin": report.origin})


def _report_sse(
    report: CommitteeReportResponse,
    events: Iterator[TextEvent],
    on_done: Callable[[TextDone], None],
) -> Iterator[bytes]:
    """Las cifras primero y después el texto a trozos; al terminar, `on_done` lo guarda."""
    yield _report_facts_sse(report)
    for event in events:
        if isinstance(event, TextDone):
            on_done(event)
        yield from text_sse([event])
