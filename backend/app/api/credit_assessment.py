"""Las otras dos variables del asesor: récord en las centrales de riesgo y eventos esperados.

Entrevista con el experto financiero (docs/entrevista-experto-financiero.md): un crédito se
evalúa con tres variables. El motor cubre la cuantitativa; aquí se suman las otras dos, sin
tocar el motor:

- **Récord** (centrales de riesgo): una calificación SBS CPP o peor, o deudas vencidas, sube la
  alerta temprana con una razón clara; dudoso o pérdida → no otorgar o derivar a comité.
- **Cualitativa** (eventos esperados: un embarazo, una obra frente al negocio): ya entran al
  flujo del motor (`ScheduleRequest.to_domain`); aquí se resumen para los avisos y el sustento.
  La descripción libre nunca sale de aquí hacia el LLM: solo "-30 % de ingresos en julio".

Y el resumen de la vista simple del asesor: semáforo, una frase y la cuota recomendada.
"""

from dataclasses import dataclass, replace

from app.agent.committee import KIND_NAMES, summarize
from app.agent.template import month_name
from app.config import BusinessPolicy, Settings
from app.domain.contract import (
    AlertLevel,
    EarlyWarning,
    Schedule,
    ScheduleResult,
    ScheduleType,
)
from app.schemas.credit_bureau import RATING_NAMES, SbsRating
from app.schemas.schedules import (
    AdvisorDecision,
    AdvisorSummaryModel,
    CreditBureauModel,
    ExpectedEventModel,
    ScheduleRequest,
    TrafficLight,
    add_months,
)

_LEVELS: tuple[AlertLevel, ...] = ("low", "medium", "high")
_LEVEL_NAMES: dict[AlertLevel, str] = {"low": "baja", "medium": "media", "high": "alta"}
# Nivel mínimo de la alerta y cuántos niveles sube por cada calificación.
_RATING_EFFECT: dict[SbsRating, tuple[AlertLevel, int]] = {
    "normal": ("low", 0),
    "cpp": ("medium", 1),
    "deficient": ("high", 2),
    "doubtful": ("high", 2),
    "loss": ("high", 2),
}
_DECISIONS: dict[TrafficLight, AdvisorDecision] = {
    "green": "grant",
    "amber": "grant_with_care",
    "red": "refer_to_committee",
}
DECLINE_RATINGS: frozenset[SbsRating] = frozenset({"doubtful", "loss"})
# Supuestos sin fuente (a validar con la Caja): desde qué probabilidad de atraso ponderada del
# cronograma recomendado el semáforo pasa a ámbar y a rojo. El rojo es el mismo umbral con el que
# la tabla de cronogramas marca la probabilidad de atraso. Se ajustan con POLICY_AMBER_P_LATE y
# POLICY_RED_P_LATE (app/config.py, docs/supuestos-a-validar.md); estos son los de por defecto.
P_LATE_AMBER: float = Settings.model_fields["policy_amber_p_late"].default
P_LATE_RED: float = Settings.model_fields["policy_red_p_late"].default


def p_late_light(
    p_late: float, amber: float = P_LATE_AMBER, red: float = P_LATE_RED
) -> TrafficLight:
    """Semáforo solo por la probabilidad de atraso (sin el récord ni la alerta temprana)."""
    if p_late >= red:
        return "red"
    return "amber" if p_late >= amber else "green"


def _policy_light(p_late: float, policy: BusinessPolicy | None) -> TrafficLight:
    """`p_late_light` con los umbrales de la política; sin ella, los de por defecto."""
    if policy is None:
        return p_late_light(p_late)
    return p_late_light(p_late, policy.amber_p_late, policy.red_p_late)


def schedule_lights(
    result: ScheduleResult, policy: BusinessPolicy | None = None
) -> dict[ScheduleType, TrafficLight]:
    """El semáforo de cada cronograma solo por su probabilidad de atraso ponderada.

    Así el frontend no repite los umbrales: rojo es lo que la tabla marca como atraso alto.
    """
    return {s.kind: _policy_light(s.p_late_weighted, policy) for s in result.schedules}


@dataclass(frozen=True)
class BureauFinding:
    """Qué cambia el récord en las centrales de riesgo."""

    reasons: list[str]
    floor: AlertLevel  # nivel mínimo de la alerta
    steps: int  # cuántos niveles sube la alerta climática
    decline: bool  # dudoso o pérdida: no otorgar o derivar a comité
    rating: SbsRating


@dataclass(frozen=True)
class Assessment:
    """El resultado del motor con el récord aplicado, y lo que se muestra al asesor."""

    result: ScheduleResult  # con la alerta temprana ajustada por el récord
    warning_reasons: list[str]
    summary: AdvisorSummaryModel
    notices: list[str]
    lights: dict[ScheduleType, TrafficLight]  # semáforo de cada cronograma, por P(atraso)


def bureau_finding(bureau: CreditBureauModel | None) -> BureauFinding | None:
    """Lo que dice el récord; None si no hay récord o es normal y sin deudas vencidas."""
    if bureau is None or (bureau.sbs_rating == "normal" and not bureau.has_overdue_debts):
        return None
    floor, steps = _RATING_EFFECT[bureau.sbs_rating]
    reasons: list[str] = []
    decline = bureau.sbs_rating in DECLINE_RATINGS
    name = RATING_NAMES[bureau.sbs_rating]
    if decline:
        reasons.append(
            f"Calificación SBS {name} en las centrales de riesgo: no otorgar; si hay razones "
            "para seguir, derivar a comité."
        )
    elif bureau.sbs_rating != "normal":
        reasons.append(f"Calificación SBS {name} en las centrales de riesgo.")
    if bureau.has_overdue_debts:
        reasons.append("Tiene deudas vencidas en otras entidades.")
        floor = _max_level(floor, "medium")
        steps = max(steps, 1)
    return BureauFinding(
        reasons=reasons, floor=floor, steps=steps, decline=decline, rating=bureau.sbs_rating
    )


def _decline_text(rating: SbsRating) -> str:
    return (
        f"No otorgar: calificación SBS {RATING_NAMES[rating]} en las centrales de riesgo. Si el "
        "asesor ve razones para seguir, derivar a comité."
    )


def _max_level(a: AlertLevel, b: AlertLevel) -> AlertLevel:
    return _LEVELS[max(_LEVELS.index(a), _LEVELS.index(b))]


def _climate_reason(warning: EarlyWarning) -> str:
    return f"Temporada de lluvias con riesgo en la zona: {_month_list(warning.risk_months)}."


def adjust_early_warning(
    warning: EarlyWarning | None, finding: BureauFinding | None, term_months: int
) -> tuple[EarlyWarning | None, list[str]]:
    """La alerta temprana con el récord: sube el nivel y suma la razón; también sus razones."""
    climate = [_climate_reason(warning)] if warning is not None and warning.risk_months else []
    if finding is None:
        return warning, climate
    reasons = [*climate, *finding.reasons]
    if finding.decline:
        recommendation = _decline_text(finding.rating)
    else:
        recommendation = "Revisar el récord antes de otorgar. " + " ".join(finding.reasons)
    if warning is None:
        return EarlyWarning(finding.floor, [], term_months, recommendation), reasons
    raised = _LEVELS[min(len(_LEVELS) - 1, _LEVELS.index(warning.level) + finding.steps)]
    adjusted = replace(
        warning,
        level=_max_level(raised, finding.floor),
        recommendation=f"{recommendation} {warning.recommendation}",
    )
    return adjusted, reasons


# Margen para preferir la cuota fija: más que el ruido de la simulación (con 4 000 trayectorias,
# unos ±0.5 puntos), para no saltar de un cronograma a otro por una diferencia que no es real.
FIXED_PREFERENCE_MARGIN = 0.02


def fixed_is_safer(fixed: Schedule, seasonal: Schedule) -> bool:
    """La cuota fija atrasa claramente menos y no deja al cliente con más presión de pago.

    Pasa sobre todo cuando el crédito supera la capacidad de pago: ningún cronograma lo
    salva, y repartir por temporada no baja el atraso.
    """
    margin = FIXED_PREFERENCE_MARGIN
    return (
        fixed.p_late_weighted < seasonal.p_late_weighted - margin
        and fixed.p_payment_pressure_weighted <= seasonal.p_payment_pressure_weighted + margin
    )


def recommended_schedule(result: ScheduleResult) -> Schedule:
    """El estacional con plan B si hay plan B que ofrecer; si no, el estacional.

    Si la cuota fija es claramente más segura (`fixed_is_safer`), la cuota fija: el estacional
    se recomienda para bajar el riesgo, no por ser estacional.
    """
    by_kind = {s.kind: s for s in result.schedules}
    reserve = by_kind.get("seasonal_plan_b")
    if reserve is not None and reserve.plan_b is not None:
        candidate = reserve
    else:
        candidate = by_kind.get("seasonal") or result.schedules[0]
    fixed = by_kind.get("fixed")
    if fixed is not None and fixed_is_safer(fixed, candidate):
        return fixed
    return candidate


def advisor_summary(
    result: ScheduleResult,
    finding: BureauFinding | None,
    n_events: int,
    policy: BusinessPolicy | None = None,
) -> AdvisorSummaryModel:
    """Semáforo, una frase de recomendación y la cuota del cronograma recomendado.

    Los umbrales del semáforo salen de `policy` (la configuración); sin ella, los de por defecto.
    """
    schedule = recommended_schedule(result)
    figures = summarize(schedule)
    name = "de " + KIND_NAMES["fixed"] if schedule.kind == "fixed" else KIND_NAMES[schedule.kind]
    p_late = schedule.p_late_weighted
    reasons: list[str] = []
    light: TrafficLight = "green"
    if finding is not None:
        reasons += finding.reasons
        light = "red" if finding.decline else "amber"
    by_p_late = _policy_light(p_late, policy)
    if by_p_late == "red":
        reasons.append(f"Probabilidad de atraso alta: {p_late:.0%} aun con el cronograma {name}.")
        light = "red"
    elif by_p_late == "amber":
        reasons.append(f"Probabilidad de atraso de {p_late:.0%} con el cronograma {name}.")
        light = "amber" if light == "green" else light
    warning = result.early_warning
    if warning is not None and warning.risk_months and warning.level in ("medium", "high"):
        reasons.append(
            f"Alerta temprana {_LEVEL_NAMES[warning.level]} por la temporada de lluvias de la zona."
        )
        light = "amber" if light == "green" else light
    if n_events:
        reasons.append(
            "Se consideró 1 evento que baja el ingreso del negocio."
            if n_events == 1
            else f"Se consideraron {n_events} eventos que bajan el ingreso del negocio."
        )
    if schedule.kind == "fixed":
        reasons.append(
            "Se recomienda la cuota fija: con este monto, el cronograma estacional no baja el "
            "riesgo de atraso."
        )
    decision = _DECISIONS[light]
    if finding is not None and finding.decline:
        recommendation = _decline_text(finding.rating)
    elif light == "red":
        recommendation = (
            f"Bajar el monto o alargar el plazo: el riesgo de atraso es alto ({p_late:.0%}); "
            "si se mantiene, derivar a comité."
        )
    elif light == "amber":
        recommendation = f"Otorgar con cuidado el cronograma {name}. {reasons[0]}"
    else:
        recommendation = (
            f"Otorgar con el cronograma {name}: la probabilidad de atraso es de {p_late:.0%}."
        )
    return AdvisorSummaryModel(
        light=light,
        decision=decision,
        recommendation=recommendation,
        recommended_schedule=schedule.kind,
        min_installment=figures.min_installment,
        max_installment=figures.max_installment,
        reasons=reasons,
    )


def _months_in_term(payload: ScheduleRequest) -> list[str]:
    return [add_months(payload.start_month, k) for k in range(payload.term_months)]


def _event_notices(payload: ScheduleRequest) -> list[str]:
    """Avisos de los eventos que caen fuera del plazo, en todo o en parte."""
    term = set(_months_in_term(payload))
    notices: list[str] = []
    for event in payload.expected_events:
        months = event.months()
        inside = [m for m in months if m in term]
        start = month_name(event.start_month)
        if not inside:
            notices.append(
                f"El evento que empieza en {start} cae fuera del plazo: no cambia las cuotas."
            )
        elif len(inside) < len(months):
            notices.append(
                f"El evento que empieza en {start} cae en parte fuera del plazo: solo cuentan "
                "los meses dentro del plazo."
            )
    return notices


def _month_list(months: list[str]) -> str:
    """'enero, febrero y diciembre de 2027'; con varios años, cada mes con su año."""
    if len({m[:4] for m in months}) == 1:
        names = [month_name(m).split(" de ")[0] for m in months]
        year = f" de {months[0][:4]}"
    else:
        names, year = [month_name(m) for m in months], ""
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " y " + names[-1]
    return joined + year


def _span(months: list[str]) -> str:
    """'en julio de 2027', 'de julio a agosto de 2027' o 'de diciembre de 2027 a enero de 2028'."""
    first, last = months[0], months[-1]
    if first == last:
        return f"en {month_name(first)}"
    if first[:4] == last[:4]:
        return f"de {month_name(first).split(' de ')[0]} a {month_name(last)}"
    return f"de {month_name(first)} a {month_name(last)}"


def event_for_committee(event: ExpectedEventModel, term: set[str]) -> str | None:
    """'evento: -30 % de ingresos de julio a agosto de 2027', sin la descripción libre.

    Solo los meses dentro del plazo; None si el evento cae entero fuera.
    """
    inside = [m for m in event.months() if m in term]
    if not inside:
        return None
    return f"evento: {event.income_change_percent:.0f} % de ingresos {_span(inside)}"


def events_for_committee(payload: ScheduleRequest) -> list[str]:
    """Los eventos dentro del plazo, como los ve el comité (y el LLM): solo cifras y meses."""
    term = set(_months_in_term(payload))
    lines = (event_for_committee(e, term) for e in payload.expected_events)
    return [line for line in lines if line is not None]


def bureau_for_committee(bureau: CreditBureauModel | None) -> str | None:
    """'calificación SBS CPP (...), con deudas vencidas'; None si no se registró."""
    if bureau is None:
        return None
    text = f"calificación SBS {RATING_NAMES[bureau.sbs_rating]}"
    if bureau.has_overdue_debts:
        text += ", con deudas vencidas en otras entidades"
    else:
        text += ", sin deudas vencidas"
    return text


def assess(
    payload: ScheduleRequest, result: ScheduleResult, policy: BusinessPolicy | None = None
) -> Assessment:
    """Aplica el récord a la alerta temprana y arma el resumen para el asesor."""
    finding = bureau_finding(payload.credit_bureau)
    warning, reasons = adjust_early_warning(result.early_warning, finding, payload.term_months)
    n_events = len(events_for_committee(payload))
    return Assessment(
        result=replace(result, early_warning=warning),
        warning_reasons=reasons,
        # Con la alerta del motor: el récord ya cuenta por su lado en el semáforo.
        summary=advisor_summary(result, finding, n_events, policy),
        notices=_event_notices(payload),
        lights=schedule_lights(result, policy),
    )
