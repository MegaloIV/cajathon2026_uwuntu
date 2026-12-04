"""Sustento de la propuesta para el comité de créditos.

Entrevista sobre el ciclo del negocio (docs/entrevista-ciclo-negocio.md, decisión 4): el
asesor presenta la propuesta al comité, y si el cronograma no es una cuota igual cada mes
tiene que sustentar por qué: "este cliente tiene estas características; con ellas, este
perfil tiene este comportamiento; y este cliente se adapta a este movimiento".

Todas las cifras salen del motor y de los datos cargados (`committee_facts`). El LLM solo
redacta con ellas (regla 3) y, si no hay LLM o falla, se usa la plantilla. Ningún dato
personal: el motor nunca recibe nombres, DNI ni RUC (regla 7).
"""

import logging
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.agent import template
from app.agent.cycle import PHASE_LABELS, BusinessCycle, CyclePhase
from app.agent.explanation import complete_text, presents_plan_b_as_automatic
from app.agent.llm import LLM, LLMError
from app.domain.contract import (
    EarlyWarning,
    LoanRequest,
    Schedule,
    ScheduleResult,
    ScheduleType,
)

logger = logging.getLogger(__name__)

# Sectores del BCRP de los que sale la temporada de cada giro (ids del catálogo).
SECTOR_NAMES: dict[str, str] = {
    "agriculture": "agropecuario (agrícola)",
    "agroexport": "agroexportación",
    "apparel": "textil y confecciones",
    "bakery": "panadería (manufactura de alimentos)",
    "construction": "construcción",
    "fishing": "pesca",
    "footwear": "cuero y calzado",
    "furniture": "muebles",
    "livestock": "agropecuario (pecuario)",
    "manufacturing": "manufactura",
    "metalworking": "metalmecánica",
    "printing": "imprenta y edición",
    "retail": "comercio",
    "services": "servicios",
    "tourism": "alojamiento y restaurantes",
}

ENFEN_NAMES = {"inactive": "no activo", "watch": "vigilancia", "alert": "alerta"}

ReportOrigin = Literal["llm", "template"]

KIND_NAMES: dict[ScheduleType, str] = {
    "fixed": "cuota fija",
    "seasonal": "estacional",
    "seasonal_plan_b": "estacional con plan B de reserva",
}

SYSTEM_PROMPT = """\
Redactas el sustento de una propuesta de crédito para el comité de créditos de una caja \
municipal del Perú. El asesor propone un cronograma que no cobra lo mismo todos los meses, y \
el comité necesita entender por qué es razonable.

Reglas:
- Usa solo las cifras que recibes, con los montos en soles ("S/") y los meses por su nombre. \
No cambies, recalcules ni propongas cuotas, montos o plazos: ya están decididos.
- Sigue este orden: 1) el negocio y su zona, con las fuentes de los datos; 2) en qué parte de \
su ciclo está hoy y cuándo están su cima y su valle; 3) cuánto puede pagar cada mes (el tope \
es una parte del excedente) y cómo las cuotas siguen ese ciclo; 4) la comparación con la \
cuota fija: probabilidad de atraso, presión de pago, valor presente para la Caja y tiempo de \
recuperación; 5) los riesgos: el récord en las centrales de riesgo y los eventos esperados \
si los hay, la alerta temprana si la hay, el período de gracia si lo hay y el plan B.
- El plan B es una oferta de reserva: si el ENFEN declara alerta o la zona entra en \
emergencia, se le ofrece al cliente y se aplica solo si lo acepta. Nunca digas que se activa \
solo o automáticamente. Si recibes "Plan B de reserva ofrecido: no", di solo que este \
crédito no tiene plan B; no digas que está pendiente de ofrecer ni que el comité decide \
cuándo presentarlo.
- La alerta temprana (préstamo pequeño primero) es otra cosa: nunca la llames plan B.
- Tono profesional, en tercera persona ("el cliente"), en español. No inventes datos del \
cliente: no tienes su nombre ni otra información que la que recibes.
- Entre 2 y 4 párrafos, sin listas, títulos ni formato. Responde solo con el sustento."""


@dataclass(frozen=True)
class ScheduleSummary:
    """Lo que el comité compara de cada cronograma."""

    kind: ScheduleType
    min_installment: float
    max_installment: float
    p_late_weighted: float
    p_late_strong_nino: float
    lender_pv: float
    client_total_cost: float
    recovery_time_months: int | None
    grace_months: list[str]
    plan_b_offered: bool
    # Presión de pago: probabilidad de que alguna cuota supere el excedente de ese mes.
    payment_pressure_weighted: float = 0.0
    payment_pressure_strong_nino: float = 0.0


@dataclass(frozen=True)
class PlanBEffect:
    """Qué cambia en un Niño fuerte si el cliente acepta el plan B (frente al estacional)."""

    pressure_before: float  # presión de pago del estacional
    pressure_after: float  # con las cuotas del plan B
    p_late_before: float
    p_late_after: float


@dataclass(frozen=True)
class CapacityMonth:
    """Capacidad de pago de un mes del plazo frente a la cuota propuesta."""

    month: str  # "YYYY-MM"
    expected_surplus: float  # excedente esperado del hogar en el escenario normal
    max_installment: float  # tope: SURPLUS_ALPHA × excedente (0 si no hay excedente)
    installment: float  # cuota del cronograma elegido
    phase: CyclePhase


@dataclass(frozen=True)
class CommitteeFacts:
    """Todo lo que entra al sustento, sin datos personales."""

    business_type: str  # nombre del giro
    sector: str  # sector BCRP del que sale la temporada
    zone: str
    province: str
    zone_exposure: float
    zone_main_activity: str | None  # actividad principal de la zona (padrón SUNAT)
    amount: float
    term_months: int
    annual_rate: float
    typical_monthly_income: float
    fixed_expenses: float
    other_household_income: float
    other_debt_payments: float
    surplus_alpha: float
    enfen_status: str
    enfen_source: str
    cycle: BusinessCycle
    capacity: list[CapacityMonth]
    chosen: ScheduleSummary
    fixed: ScheduleSummary
    early_warning: EarlyWarning | None
    sources: list[str]
    evaluation_month: int | None = None  # mes del año del ingreso evaluado; None: ingreso típico
    plan_b_effect: PlanBEffect | None = None  # solo si el plan B se ofrece
    rain_signal: str | None = None  # lluvia de la temporada en la zona (CHIRPS), informativa
    # Récord en las centrales de riesgo, solo la calificación agregada ("calificación SBS CPP…")
    credit_bureau: str | None = None
    # Eventos esperados, sin su descripción libre: "evento: -30 % de ingresos en julio de 2027"
    income_events: list[str] = field(default_factory=list)


def summarize(schedule: Schedule) -> ScheduleSummary:
    """Las cifras del cronograma que se comparan en el comité."""
    grace = set(schedule.grace_period.months) if schedule.grace_period else set()
    amounts = [amount for month, amount, _ in schedule.installments if month not in grace]
    amounts = amounts or [amount for _, amount, _ in schedule.installments]
    return ScheduleSummary(
        kind=schedule.kind,
        min_installment=round(min(amounts), 2),  # fuera del período de gracia
        max_installment=round(max(amounts), 2),
        p_late_weighted=round(schedule.p_late_weighted, 3),
        p_late_strong_nino=round(schedule.p_late.get("strong_nino", 0.0), 3),
        lender_pv=round(schedule.lender_pv, 2),
        client_total_cost=round(schedule.client_total_cost, 2),
        recovery_time_months=schedule.recovery_time_months,
        grace_months=list(schedule.grace_period.months) if schedule.grace_period else [],
        plan_b_offered=schedule.plan_b is not None,
        payment_pressure_weighted=round(schedule.p_payment_pressure_weighted, 3),
        payment_pressure_strong_nino=round(schedule.p_payment_pressure.get("strong_nino", 0.0), 3),
    )


def capacity_by_month(
    schedule: Schedule,
    normal_surplus: np.ndarray,
    surplus_alpha: float,
    cycle_phases: dict[int, CyclePhase],
) -> list[CapacityMonth]:
    """Excedente, tope y cuota de cada mes del plazo.

    `normal_surplus` es el excedente esperado del motor en el escenario normal, un valor
    por cuota; `cycle_phases` da la fase de cada mes del año (1 = enero).
    """
    surplus_values = np.asarray(normal_surplus, dtype=float)
    if not np.all(np.isfinite(surplus_values)):
        raise ValueError("El excedente esperado tiene valores no finitos (NaN o infinito)")
    if not 0 < surplus_alpha <= 1:
        raise ValueError(f"SURPLUS_ALPHA fuera de (0, 1]: {surplus_alpha}")
    missing = set(range(1, 13)) - set(cycle_phases)
    if missing:
        raise ValueError(f"Faltan las fases del ciclo de los meses {sorted(missing)}")
    out: list[CapacityMonth] = []
    for (month, amount, _), surplus in zip(schedule.installments, surplus_values, strict=True):
        out.append(
            CapacityMonth(
                month=month,
                expected_surplus=round(float(surplus), 2),
                max_installment=round(max(0.0, surplus_alpha * float(surplus)), 2),
                installment=round(amount, 2),
                phase=cycle_phases[int(month[5:7])],
            )
        )
    return out


def chosen_schedule(result: ScheduleResult, kind: ScheduleType) -> Schedule:
    """El cronograma elegido; `ValueError` si el motor no lo devolvió."""
    for schedule in result.schedules:
        if schedule.kind == kind:
            return schedule
    raise ValueError(f"El motor no devolvió el cronograma {kind}")


def data_sources(
    sector: str,
    enfen_source: str,
    is_demo: bool,
    zone_season_weight: float = 0.0,
    has_other_supplier: bool = False,
) -> list[str]:
    """Fuentes de cada parte del sustento, para que el comité sepa de dónde sale.

    `zone_season_weight` (0 a 0.5) es el peso de la actividad principal de la zona en la
    temporada del cliente; `has_other_supplier`, que el giro tiene un rubro proveedor distinto.
    """
    if is_demo:
        return ["Datos de demostración: todavía no hay catálogo real cargado"]
    season = f"BCRP, serie mensual del sector {_sector(sector)}: temporada del giro"
    if zone_season_weight > 0:
        season += (
            ", combinada con la de la actividad principal de la zona "
            f"(padrón SUNAT), con un peso de {zone_season_weight:.0%}"
        )
    shock = "ICEN (IGP) y años análogos 1998, 2017 y 2023: probabilidad y golpe de cada escenario"
    if has_other_supplier:
        shock += "; el golpe considera también el del rubro proveedor del giro"
    return [
        "Padrón reducido RUC de SUNAT, agregado por zona y giro (sin datos de empresas)",
        season,
        "CENEPRED/SIGRID: escenario de riesgo por El Niño (exposición de la zona)",
        "CHIRPS v3.0 (UCSB): temporada de lluvias de la zona",
        shock,
        f"ENFEN: {enfen_source}",
    ]


def build_facts(
    *,
    request: LoanRequest,
    result: ScheduleResult,
    chosen: ScheduleType,
    cycle: BusinessCycle,
    cycle_phases: dict[int, CyclePhase],
    normal_surplus: np.ndarray,
    surplus_alpha: float,
    business_type: str,
    sector: str,
    zone: str,
    province: str,
    zone_exposure: float,
    main_activity: tuple[str, float] | None,
    enfen_source: str,
    is_demo: bool,
    zone_season_weight: float = 0.0,
    has_other_supplier: bool = False,
    rain_signal: str | None = None,
    credit_bureau: str | None = None,
    income_events: list[str] | None = None,
) -> CommitteeFacts:
    """Junta las cifras del motor y de los catálogos; `ValueError` si falta el cronograma."""
    schedule = chosen_schedule(result, chosen)
    activity = (
        f"{main_activity[0]} ({main_activity[1]:.0%} de las empresas con giro identificado "
        "en el padrón SUNAT)"
        if main_activity is not None
        else None
    )
    return CommitteeFacts(
        business_type=business_type,
        sector=sector,
        zone=zone,
        province=province,
        zone_exposure=round(zone_exposure, 2),
        zone_main_activity=activity,
        amount=request.amount,
        term_months=request.term_months,
        annual_rate=request.annual_rate,
        typical_monthly_income=request.profile.typical_monthly_income,
        fixed_expenses=request.profile.fixed_expenses,
        other_household_income=request.profile.other_household_income,
        other_debt_payments=request.profile.other_debt_payments,
        surplus_alpha=surplus_alpha,
        enfen_status=result.enfen_status,
        enfen_source=enfen_source,
        cycle=cycle,
        capacity=capacity_by_month(schedule, normal_surplus, surplus_alpha, cycle_phases),
        chosen=summarize(schedule),
        fixed=summarize(chosen_schedule(result, "fixed")),
        early_warning=result.early_warning,
        sources=[
            *data_sources(sector, enfen_source, is_demo, zone_season_weight, has_other_supplier),
            *(
                ["CHIRPS v3.0 (UCSB): lluvia de la temporada en curso frente a la normal 1991-2020"]
                if rain_signal and not is_demo
                else []
            ),
        ],
        evaluation_month=request.profile.evaluation_month,
        plan_b_effect=_plan_b_effect(result),
        rain_signal=rain_signal,
        credit_bureau=credit_bureau,
        income_events=list(income_events or []),
    )


def _plan_b_effect(result: ScheduleResult) -> PlanBEffect | None:
    """Presión de pago y P(atraso) en Niño fuerte con y sin plan B; None si no se ofrece."""
    reserve = next((s for s in result.schedules if s.kind == "seasonal_plan_b"), None)
    seasonal = next((s for s in result.schedules if s.kind == "seasonal"), None)
    if reserve is None or seasonal is None or reserve.plan_b is None:
        return None
    return PlanBEffect(
        pressure_before=round(seasonal.p_payment_pressure.get("strong_nino", 0.0), 3),
        pressure_after=round(reserve.p_payment_pressure.get("strong_nino", 0.0), 3),
        p_late_before=round(seasonal.p_late.get("strong_nino", 0.0), 3),
        p_late_after=round(reserve.p_late.get("strong_nino", 0.0), 3),
    )


def _plan_b_effect_sentence(e: PlanBEffect) -> str:
    return (
        "Si el cliente acepta el plan B, en un Niño fuerte la presión de pago "
        f"{_change(e.pressure_before, e.pressure_after)} y la probabilidad de atraso "
        f"{_change(e.p_late_before, e.p_late_after)}."
    )


def committee_report(llm: LLM | None, facts: CommitteeFacts) -> tuple[str, ReportOrigin]:
    """Sustento redactado por el LLM o, si no hay LLM o falla, por la plantilla."""
    fallback = template_report(facts)
    if llm is None:
        return fallback, "template"
    try:
        text = complete_text(llm, SYSTEM_PROMPT, build_user_message(facts))
        if presents_plan_b_as_automatic(text):
            raise LLMError("el LLM presentó el plan B como automático")
        return text, "llm"
    except LLMError as e:
        logger.warning("Sustento para el comité por plantilla: %s", e)
    return fallback, "template"


# ---------------------------------------------------------------------------------
# Plantilla (sin LLM)
# ---------------------------------------------------------------------------------


def template_report(f: CommitteeFacts) -> str:
    """Sustento en tres párrafos: perfil y ciclo, capacidad y cuotas, comparación y riesgos."""
    return "\n\n".join([_profile_paragraph(f), _capacity_paragraph(f), _risk_paragraph(f)])


def _profile_paragraph(f: CommitteeFacts) -> str:
    activity = (
        f" La actividad principal de la zona es {f.zone_main_activity}."
        if f.zone_main_activity
        else ""
    )
    peaks, valleys = _phase_months(f, "peak"), _phase_months(f, "valley")
    if f.cycle.current_phase == "flat":
        cycle = "El negocio casi no tiene temporada: sus ingresos son parejos durante el año."
    else:
        cycle = (
            f"Hoy ({_month(f.cycle.evaluation_month)}) el negocio está en "
            f"{_phase(f.cycle.current_phase)}; sus meses de cima son {_join(peaks)}, y los de "
            f"valle, {_join(valleys)}."
        )
    return (
        f"Giro: {f.business_type}, en {f.zone} ({f.province}). La temporada del giro sale "
        f"de la serie mensual del BCRP del sector {_sector(f.sector)}, combinada con los "
        f"meses fuertes y flojos que declaró el cliente; la zona tiene una exposición de "
        f"{f.zone_exposure:.2f} (de 0 a 1) a inundaciones y huaicos según CENEPRED.{activity} "
        f"{cycle}"
    )


def _capacity_paragraph(f: CommitteeFacts) -> str:
    paying = [c for c in f.capacity if c.max_installment > 0]
    if not paying:
        capacity = "El excedente esperado no alcanza para pagar en ningún mes del plazo."
    else:
        low = min(paying, key=lambda c: c.max_installment)
        high = max(paying, key=lambda c: c.max_installment)
        capacity = (
            f"Con {_income_phrase(f)} y gastos "
            f"fijos de {template.soles(f.fixed_expenses)}, la cuota máxima "
            f"({f.surplus_alpha:.0%} del excedente esperado) va de "
            f"{template.soles(low.max_installment)} en {_month(low.month)} a "
            f"{template.soles(high.max_installment)} en {_month(high.month)}."
        )
    c = f.chosen
    grace = (
        f" Tiene período de gracia en {_join([_month(m) for m in c.grace_months])}, por el "
        "ciclo productivo."
        if c.grace_months
        else ""
    )
    return (
        f"Se propone un crédito de {template.soles(f.amount)} a {f.term_months} meses con una "
        f"TEA de {f.annual_rate:.0%}. {capacity} El cronograma {KIND_NAMES[c.kind]} cobra "
        f"cuotas de {template.soles(c.min_installment)} a {template.soles(c.max_installment)}"
        f", más altas en la cima del negocio y más bajas en su valle.{grace}"
        f"{_over_capacity_sentence(f)}"
    )


def _over_capacity_sentence(f: CommitteeFacts) -> str:
    """Los meses en que la cuota propuesta supera la cuota máxima: el comité tiene que verlos."""
    over = [c for c in f.capacity if c.installment > c.max_installment + 0.01]
    if not over:
        return ""
    months = _join([_month(c.month) for c in over])
    worst = max(over, key=lambda c: c.installment - c.max_installment)
    return (
        f" Atención: en {months} la cuota supera la cuota máxima (la mayor diferencia es en "
        f"{_month(worst.month)}: {template.soles(worst.installment)} frente a "
        f"{template.soles(worst.max_installment)}); el monto pedido excede la capacidad de "
        "pago y conviene revisarlo."
    )


def _risk_paragraph(f: CommitteeFacts) -> str:
    c, fixed = f.chosen, f.fixed
    parts = [
        f"Frente a la cuota fija, la probabilidad de atraso "
        f"{_change(fixed.p_late_weighted, c.p_late_weighted)} (en un Niño fuerte, "
        f"{_change(fixed.p_late_strong_nino, c.p_late_strong_nino)}), y el valor presente para "
        "la Caja es "
        f"{template.soles(c.lender_pv)}, frente a {template.soles(fixed.lender_pv)} con la "
        "cuota fija.",
        "La probabilidad de que alguna cuota supere lo que el negocio deja ese mes (la presión "
        "de pago, sin contar ahorro previo) "
        f"{_change(fixed.payment_pressure_weighted, c.payment_pressure_weighted)} "
        "(en un Niño fuerte, "
        f"{_change(fixed.payment_pressure_strong_nino, c.payment_pressure_strong_nino)}).",
    ]
    if c.recovery_time_months is not None and c.recovery_time_months == fixed.recovery_time_months:
        parts.append(
            f"La Caja recupera la mitad de lo prestado en el mes {c.recovery_time_months}, "
            "igual que con la cuota fija."
        )
    elif c.recovery_time_months is not None and fixed.recovery_time_months is not None:
        parts.append(
            f"La Caja recupera la mitad de lo prestado en el mes {c.recovery_time_months}, "
            f"frente al mes {fixed.recovery_time_months} con la cuota fija."
        )
    if f.credit_bureau:
        parts.append(f"Centrales de riesgo: {f.credit_bureau}.")
    if f.income_events:
        parts.append(
            "Eventos esperados que bajan el ingreso, ya considerados en el excedente y en las "
            f"cuotas: {'; '.join(f.income_events)}."
        )
    if f.early_warning is not None:
        parts.append(f"Alerta temprana: {f.early_warning.recommendation}")
    if c.plan_b_offered:
        parts.append(
            "Además, se le ofrece un plan B de reserva: si el ENFEN declara alerta o la zona "
            "entra en emergencia, el cliente puede aceptar pagar menos en los meses de lluvia; "
            "se aplica solo si lo acepta."
        )
        if f.plan_b_effect is not None:
            parts.append(_plan_b_effect_sentence(f.plan_b_effect))
    if f.rain_signal:
        parts.append(f.rain_signal)
    parts.append(f"Estado ENFEN vigente: {_enfen(f.enfen_status)} ({f.enfen_source}).")
    return " ".join(parts)


# ---------------------------------------------------------------------------------
# Mensaje para el LLM
# ---------------------------------------------------------------------------------


def build_user_message(f: CommitteeFacts) -> str:
    """Las cifras del sustento en texto, con meses por su nombre y montos en soles."""
    c, fixed = f.chosen, f.fixed
    lines = [
        "Propuesta de crédito:",
        f"- Negocio: {f.business_type}, en {f.zone} ({f.province})",
        f"- Temporada del giro: serie mensual del BCRP del sector {_sector(f.sector)}, "
        "combinada con los meses "
        "fuertes y flojos que declaró el cliente",
        f"- Exposición de la zona a inundaciones y huaicos (CENEPRED, 0 a 1): "
        f"{f.zone_exposure:.2f}",
    ]
    if f.zone_main_activity:
        lines.append(f"- Actividad principal de la zona: {f.zone_main_activity}")
    lines += [
        f"- Monto: {template.soles(f.amount)}, plazo {f.term_months} meses, TEA "
        f"{f.annual_rate:.0%}",
        f"- {_income_label(f)} del negocio: {template.soles(f.typical_monthly_income)}; gastos "
        f"fijos: {template.soles(f.fixed_expenses)}; otros ingresos del hogar: "
        f"{template.soles(f.other_household_income)}; cuotas de otros créditos: "
        f"{template.soles(f.other_debt_payments)}",
        f"- Tope de cuota: {f.surplus_alpha:.0%} del excedente esperado",
        f"- Ciclo: hoy ({_month(f.cycle.evaluation_month)}) está en "
        f"{_phase(f.cycle.current_phase)}; cima: {_join(_phase_months(f, 'peak'))}; valle: "
        f"{_join(_phase_months(f, 'valley'))}",
        f"- Cronograma propuesto: {KIND_NAMES[c.kind]}. Mes por mes (cuota máxima → cuota "
        "propuesta, fase del ciclo):",
        *(
            f"  - {_month(m.month)}: {template.soles(m.max_installment)} → "
            f"{template.soles(m.installment)} ({_phase(m.phase)})"
            for m in f.capacity
        ),
    ]
    if c.grace_months:
        lines.append(f"- Período de gracia: {_join([_month(m) for m in c.grace_months])}")
    lines += [
        f"- Probabilidad de atraso: cuota fija {fixed.p_late_weighted:.0%}, propuesto "
        f"{c.p_late_weighted:.0%}; en Niño fuerte: {fixed.p_late_strong_nino:.0%} y "
        f"{c.p_late_strong_nino:.0%}",
        f"- Presión de pago (alguna cuota supera el excedente de ese mes): cuota fija "
        f"{fixed.payment_pressure_weighted:.0%}, propuesto {c.payment_pressure_weighted:.0%}; "
        f"en Niño fuerte: {fixed.payment_pressure_strong_nino:.0%} y "
        f"{c.payment_pressure_strong_nino:.0%}",
        f"- Valor presente para la Caja: cuota fija {template.soles(fixed.lender_pv)}, "
        f"propuesto {template.soles(c.lender_pv)}",
        f"- Costo total para el cliente: cuota fija {template.soles(fixed.client_total_cost)}, "
        f"propuesto {template.soles(c.client_total_cost)}",
        f"- Mes en que la Caja recupera la mitad de lo prestado: cuota fija "
        f"{fixed.recovery_time_months or 'no lo alcanza'}, propuesto "
        f"{c.recovery_time_months or 'no lo alcanza'}",
        f"- Plan B de reserva ofrecido: {'sí' if c.plan_b_offered else 'no'}",
        *(
            [
                f"- Efecto del plan B en un Niño fuerte (estacional → con plan B): presión de "
                f"pago {f.plan_b_effect.pressure_before:.0%} → "
                f"{f.plan_b_effect.pressure_after:.0%}; probabilidad de atraso "
                f"{f.plan_b_effect.p_late_before:.0%} → {f.plan_b_effect.p_late_after:.0%}"
            ]
            if f.plan_b_effect is not None
            else []
        ),
        f"- Estado ENFEN: {_enfen(f.enfen_status)} ({f.enfen_source})",
    ]
    if f.credit_bureau:
        lines.append(f"- Centrales de riesgo: {f.credit_bureau}")
    if f.income_events:
        lines.append(
            "- Eventos esperados (ya considerados en el excedente y en las cuotas): "
            + "; ".join(f.income_events)
        )
    if f.early_warning is not None:
        lines.append(
            f"- Alerta temprana ({f.early_warning.level}): {f.early_warning.recommendation}"
        )
    if f.rain_signal:
        lines.append(f"- Lluvia de la temporada: {f.rain_signal}")
    lines.append("- Fuentes: " + "; ".join(f.sources))
    return "\n".join(lines)


def _income_label(f: CommitteeFacts) -> str:
    """'Ingreso típico', o 'Ingreso evaluado en <mes>' si el asesor evaluó un mes concreto."""
    if f.evaluation_month is None:
        return "Ingreso típico"
    return f"Ingreso evaluado en {template.MONTH_NAMES[f.evaluation_month - 1]}"


def _income_phrase(f: CommitteeFacts) -> str:
    income = template.soles(f.typical_monthly_income)
    if f.evaluation_month is None:
        return f"un ingreso típico de {income}"
    return f"el {_income_label(f).lower()} ({income})"


def _change(before: float, after: float) -> str:
    """'baja de 9% a 4%', 'sube de 1% a 4%' o 'se mantiene en 4%' (en puntos porcentuales)."""
    if round(after, 2) < round(before, 2):
        return f"baja de {before:.0%} a {after:.0%}"
    if round(after, 2) > round(before, 2):
        return f"sube de {before:.0%} a {after:.0%}"
    return f"se mantiene en {after:.0%}"


def _sector(sector: str) -> str:
    return SECTOR_NAMES.get(sector, sector)


def _enfen(status: str) -> str:
    return ENFEN_NAMES.get(status, status)


def _phase_months(f: CommitteeFacts, phase: CyclePhase) -> list[str]:
    return [_month_only(m.month) for m in f.cycle.months if m.phase == phase]


def _phase(phase: CyclePhase) -> str:
    return {"flat": "un período parejo"}.get(phase, f"su {PHASE_LABELS[phase]}")


def _month(month: str) -> str:
    return template.month_name(month)


def _month_only(month: str) -> str:
    return template.month_name(month).split(" de ")[0]


def _join(items: list[str]) -> str:
    if not items:
        return "ninguno"
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " y " + items[-1]
