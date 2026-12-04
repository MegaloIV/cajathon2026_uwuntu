"""Esquemas de POST /schedules (funcionalidad crítica) y de su explicación."""

from collections.abc import Mapping
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.domain.contract import (
    AlertLevel,
    EarlyWarning,
    EnfenStatus,
    GracePeriod,
    GraceType,
    LoanRequest,
    PlanB,
    Scenario,
    Schedule,
    ScheduleResult,
    ScheduleType,
)
from app.schemas.common import (
    MAX_TERM_MONTHS,
    CatalogId,
    EchoedOutputModel,
    InputModel,
    Integer,
    Month,
    OutputModel,
    Probability,
    RequestMonth,
    Soles,
    round_amount,
)
from app.schemas.profile import ClientProfileModel
from app.schemas.rain import RainConfirmationModel

# Calificación SBS del deudor (Res. SBS 11356-2008): normal, CPP (con problemas potenciales),
# deficiente, dudoso y pérdida.
SbsRating = Literal["normal", "cpp", "deficient", "doubtful", "loss"]
MAX_EXPECTED_EVENTS = 10
MAX_EVENT_DESCRIPTION = 80


def add_months(month: str, count: int) -> str:
    """'2027-11' + 3 → '2028-02'."""
    year, number = (int(x) for x in month.split("-"))
    total = year * 12 + number - 1 + count
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


class CreditBureauModel(InputModel):
    """Récord en las centrales de riesgo (primera variable del experto), que consulta el asesor.

    Solo la calificación agregada: ningún dato que identifique al cliente.
    """

    sbs_rating: SbsRating = Field(
        description="Calificación SBS del cliente: normal, cpp (con problemas potenciales), "
        "deficient (deficiente), doubtful (dudoso) o loss (pérdida)"
    )
    has_overdue_debts: bool = Field(
        default=False, description="Si hoy tiene deudas vencidas en otras entidades"
    )


class ExpectedEventModel(InputModel):
    """Evento que bajará el ingreso del negocio en meses concretos (evaluación cualitativa).

    Por ejemplo, un embarazo en el hogar o una obra frente al negocio. La descripción es solo
    para el asesor: nunca se envía al LLM.
    """

    description: str = Field(
        min_length=1,
        max_length=MAX_EVENT_DESCRIPTION,
        pattern=r"[^ \t\n\r]",
        description=f"Descripción corta (hasta {MAX_EVENT_DESCRIPTION} caracteres), sin nombres "
        "ni documentos",
        examples=["Obra de la pista frente al taller"],
    )
    start_month: RequestMonth = Field(description="Primer mes afectado (YYYY-MM)")
    duration_months: Integer = Field(ge=1, le=MAX_TERM_MONTHS, description="Meses que dura")
    income_change_percent: float = Field(
        ge=-100,
        lt=0,
        description="Cambio del ingreso del negocio en esos meses, en % (-30 = baja 30 %). "
        "-100 deja el mes sin ingreso del negocio (va con período de gracia)",
    )

    def months(self) -> list[str]:
        """Los meses "YYYY-MM" que cubre el evento."""
        return [add_months(self.start_month, k) for k in range(self.duration_months)]


class ScheduleRequest(InputModel):
    business_type: CatalogId = Field(examples=["footwear"])
    zone: CatalogId = Field(examples=["el_porvenir"])
    amount: float = Field(gt=0, le=1_000_000, description="Monto del préstamo en soles")
    term_months: Integer = Field(ge=1, le=MAX_TERM_MONTHS)
    annual_rate: float = Field(
        gt=0, lt=3, description="Tasa efectiva anual en decimales (0.35 = 35 %)"
    )
    start_month: RequestMonth
    profile: ClientProfileModel
    credit_bureau: CreditBureauModel | None = Field(
        default=None,
        description="Récord en las centrales de riesgo. Una calificación CPP o peor, o deudas "
        "vencidas, sube la alerta temprana; dudoso o pérdida: no otorgar o derivar a comité. "
        "null si el asesor no lo registró",
    )
    expected_events: list[ExpectedEventModel] = Field(
        default_factory=list,
        max_length=MAX_EXPECTED_EVENTS,
        description="Eventos que bajarán el ingreso del negocio en meses concretos: se aplican "
        "al flujo antes de simular (P(atraso), presión de pago y cronograma estacional). Los "
        "meses fuera del plazo no cuentan",
    )

    def to_domain(self) -> LoanRequest:
        year, month = (int(x) for x in self.start_month.split("-"))
        return LoanRequest(
            business_type=self.business_type,
            zone=self.zone,
            amount=self.amount,
            term_months=self.term_months,
            annual_rate=self.annual_rate,
            start_month=date(year, month, 1),
            profile=self.profile.to_domain(),
            income_adjustments=tuple(
                (m, 1 + e.income_change_percent / 100)
                for e in self.expected_events
                for m in e.months()
            ),
        )


class InstallmentModel(EchoedOutputModel):
    month: Month
    amount: Soles
    interest_only: bool


class GracePeriodModel(EchoedOutputModel):
    kind: GraceType = Field(description="full: no paga; partial: paga solo intereses")
    months: list[Month] = Field(max_length=MAX_TERM_MONTHS)

    @classmethod
    def from_domain(cls, g: GracePeriod) -> "GracePeriodModel":
        return cls(kind=g.kind, months=g.months)


class PlannedInstallmentModel(EchoedOutputModel):
    month: Month
    amount: Soles


class PlanBModel(EchoedOutputModel):
    """Plan de reserva: con el disparador se ofrece al cliente; se aplica solo si lo acepta."""

    # Topes también para cuando vuelve en `POST /schedules/explanation`: el texto llega al LLM.
    trigger: str = Field(max_length=300)
    zone: str = Field(max_length=64)
    activatable_months: list[Month] = Field(max_length=MAX_TERM_MONTHS)
    minimum_installment: Soles
    recovery_months: list[Month] = Field(max_length=MAX_TERM_MONTHS)
    installments_if_accepted: list[PlannedInstallmentModel] = Field(
        max_length=MAX_TERM_MONTHS,
        description="Cuotas si el cliente acepta el plan B; mientras no acepte, rigen las del "
        "cronograma",
    )
    rain_confirmation: RainConfirmationModel | None = Field(
        default=None,
        description="Lluvia de la temporada en la zona frente a lo normal (CHIRPS). Informativa: "
        "no cambia las cuotas ni la oferta. Con `confirmed: true`, el asesor puede contactar "
        "primero a este cliente. null si no hay dato de la temporada",
    )

    @classmethod
    def from_domain(
        cls, p: PlanB, rain_confirmation: RainConfirmationModel | None = None
    ) -> "PlanBModel":
        return cls(
            trigger=p.trigger,
            zone=p.zone,
            activatable_months=p.activatable_months,
            minimum_installment=round_amount(p.minimum_installment),
            recovery_months=p.recovery_months,
            installments_if_accepted=[
                PlannedInstallmentModel(month=m, amount=round_amount(x))
                for m, x in p.installments_if_accepted
            ],
            rain_confirmation=rain_confirmation,
        )


class EarlyWarningModel(OutputModel):
    """Recomendación al asesor. La exposición de la zona nunca niega el crédito; el récord en
    las centrales de riesgo sí puede llevar a no otorgarlo o a derivarlo a comité."""

    level: AlertLevel
    risk_months: list[Month] = Field(
        description="Meses de riesgo climático; vacío si la alerta sale solo del récord en las "
        "centrales de riesgo"
    )
    max_recommended_term: int = Field(ge=1)
    recommendation: str
    reasons: list[str] = Field(
        default_factory=list,
        description="Por qué el nivel es ese, en frases cortas (p. ej. la calificación SBS)",
    )

    @classmethod
    def from_domain(cls, a: EarlyWarning, reasons: list[str] | None = None) -> "EarlyWarningModel":
        return cls(
            level=a.level,
            risk_months=a.risk_months,
            max_recommended_term=a.max_recommended_term,
            recommendation=a.recommendation,
            reasons=reasons or [],
        )


TrafficLight = Literal["green", "amber", "red"]
AdvisorDecision = Literal["grant", "grant_with_care", "refer_to_committee"]


class AdvisorSummaryModel(OutputModel):
    """Vista simple para el asesor: semáforo, una frase y la cuota del cronograma recomendado."""

    light: TrafficLight = Field(description="green (verde), amber (ámbar) o red (rojo)")
    decision: AdvisorDecision = Field(
        description="grant (otorgar), grant_with_care (otorgar con cuidado) o "
        "refer_to_committee (no otorgar / derivar a comité)"
    )
    recommendation: str = Field(description="Una frase, lista para mostrar")
    recommended_schedule: ScheduleType = Field(
        description="seasonal_plan_b si hay plan B que ofrecer; si no, seasonal"
    )
    min_installment: Soles = Field(description="Cuota más baja, fuera del período de gracia")
    max_installment: Soles = Field(description="Cuota más alta")
    reasons: list[str] = Field(description="Por qué el color, en frases cortas")


class ScheduleModel(EchoedOutputModel):
    kind: ScheduleType
    installments: list[InstallmentModel] = Field(min_length=1, max_length=MAX_TERM_MONTHS)
    grace_period: GracePeriodModel | None
    lender_pv: Soles = Field(description="Valor presente para la Caja")
    client_total_cost: Soles
    p_late: dict[Scenario, Probability] = Field(description="Probabilidad de atraso por escenario")
    p_late_weighted: Probability
    p_payment_pressure: dict[Scenario, Probability] = Field(
        default_factory=dict,
        description="Presión de pago por escenario: probabilidad de que alguna cuota supere el "
        "excedente de ese mes, sin ahorro previo (riesgo de tener que pedir prestado en otra "
        "entidad para pagarla). Se muestra junto a p_late, que cuenta la caja acumulada",
    )
    p_payment_pressure_weighted: Probability = Field(
        default=0.0, description="Presión de pago ponderada por la probabilidad de cada escenario"
    )
    plan_b: PlanBModel | None = Field(
        description="Oferta de plan B; null si la zona no tiene riesgo o el plan B no reduce el "
        "atraso"
    )
    recovery_time_months: Integer | None = Field(
        description="Mes en que la Caja recupera la mitad de lo prestado en valor presente "
        "(indicador del punto medio del experto); null si no lo alcanza en el plazo"
    )
    light: TrafficLight | None = Field(
        default=None,
        description="Semáforo de este cronograma solo por p_late_weighted, con los umbrales de "
        "la API (POLICY_AMBER_P_LATE y POLICY_RED_P_LATE): green, amber o red (rojo = "
        "probabilidad de atraso alta). null en evaluaciones guardadas antes de este campo",
    )

    @classmethod
    def from_domain(
        cls,
        c: Schedule,
        rain_confirmation: RainConfirmationModel | None = None,
        light: TrafficLight | None = None,
    ) -> "ScheduleModel":
        return cls(
            kind=c.kind,
            installments=[
                InstallmentModel(month=m, amount=round_amount(x), interest_only=io)
                for m, x, io in c.installments
            ],
            grace_period=GracePeriodModel.from_domain(c.grace_period) if c.grace_period else None,
            lender_pv=round_amount(c.lender_pv),
            client_total_cost=round_amount(c.client_total_cost),
            p_late=c.p_late,  # pyright: ignore[reportArgumentType]  # Pydantic valida las claves
            p_late_weighted=c.p_late_weighted,
            p_payment_pressure=c.p_payment_pressure,  # pyright: ignore[reportArgumentType]
            p_payment_pressure_weighted=c.p_payment_pressure_weighted,
            plan_b=PlanBModel.from_domain(c.plan_b, rain_confirmation) if c.plan_b else None,
            recovery_time_months=c.recovery_time_months,
            light=light,
        )


CyclePhase = Literal["rising", "peak", "falling", "valley", "flat"]


class CycleMonthModel(OutputModel):
    month: Month
    factor: float = Field(
        ge=0, description="Ingreso esperado del mes ÷ promedio de los meses con ingreso"
    )
    phase: CyclePhase
    relative_to_evaluation: float | None = Field(
        ge=0,
        description="Ingreso esperado del mes ÷ el del mes de la evaluación: si hoy el cliente "
        "puede pagar X, ese mes podría pagar X × este valor. null si hoy no tiene ingreso",
    )


class BusinessCycleModel(OutputModel):
    """En qué parte de su ciclo está el negocio (entrevista sobre el ciclo del negocio)."""

    evaluation_month: Month = Field(description="Mes en que se evalúa al cliente (hoy)")
    current_phase: CyclePhase = Field(
        description="rising (creciente), peak (cima), falling (declive), valley (valle) o "
        "flat (parejo: el negocio casi no tiene temporada)"
    )
    amplitude: float = Field(
        ge=0, description="Máximo − mínimo de los factores: qué tan marcada es la temporada"
    )
    months: list[CycleMonthModel] = Field(description="12 meses desde el mes de la evaluación")


_RELAXED_EPSILON = "Se relajó ε de "


def _plain_notice(notice: str) -> str:
    """Traduce los avisos técnicos del motor a un texto que entienda el asesor."""
    if notice.startswith(_RELAXED_EPSILON):
        return (
            "Con la tolerancia de atraso habitual no había un cronograma que el cliente pudiera "
            "pagar: se muestra el más seguro posible, con más riesgo del usual."
        )
    return notice


class SchedulesResponse(OutputModel):
    scenarios: dict[Scenario, Probability]
    enfen_status: EnfenStatus
    early_warning: EarlyWarningModel | None
    schedules: list[ScheduleModel] = Field(
        description="Siempre 3, en este orden: fixed, seasonal, seasonal_plan_b"
    )
    notices: list[str]
    compute_time_ms: int
    evaluation_id: UUID | None = Field(
        default=None,
        description="Id con el que se guarda la evaluación (en segundo plano), para seguir el "
        "flujo del plan B en /evaluations/{evaluation_id}/plan-b; null si no se guarda (sin "
        "Supabase u OFFLINE_MODE)",
    )
    cycle: BusinessCycleModel | None = Field(
        default=None,
        description="Ciclo del negocio desde hoy: la fase actual y los próximos 12 meses",
    )
    summary: AdvisorSummaryModel | None = Field(
        default=None,
        description="Vista simple para el asesor: semáforo, recomendación en una frase y cuota "
        "del cronograma recomendado",
    )

    @classmethod
    def from_domain(
        cls,
        r: ScheduleResult,
        elapsed_ms: int,
        extra_notices: list[str],
        evaluation_id: UUID | None = None,
        cycle: BusinessCycleModel | None = None,
        rain_confirmation: RainConfirmationModel | None = None,
        warning_reasons: list[str] | None = None,
        summary: AdvisorSummaryModel | None = None,
        lights: Mapping[ScheduleType, TrafficLight] | None = None,
    ) -> "SchedulesResponse":
        """`lights`: el semáforo de cada cronograma (la capa api/ lo calcula con la política)."""
        lights = lights or {}
        return cls(
            scenarios=r.scenarios,  # pyright: ignore[reportArgumentType]
            enfen_status=r.enfen_status,
            early_warning=EarlyWarningModel.from_domain(r.early_warning, warning_reasons)
            if r.early_warning
            else None,
            schedules=[
                ScheduleModel.from_domain(c, rain_confirmation, lights.get(c.kind))
                for c in r.schedules
            ],
            notices=[*map(_plain_notice, r.notices), *extra_notices],
            compute_time_ms=elapsed_ms,
            evaluation_id=evaluation_id,
            cycle=cycle,
            summary=summary,
        )


class ExplanationRequest(InputModel):
    """El cronograma elegido, tal como lo devolvió `POST /schedules` (hasta 60 cuotas)."""

    business_type: CatalogId
    zone: CatalogId
    schedule: ScheduleModel


class ExplanationResponse(OutputModel):
    text: str
    origin: Literal["llm", "template"]


class CommitteeReportRequest(ScheduleRequest):
    """La misma solicitud de `POST /schedules` y el cronograma que el asesor propone."""

    chosen_schedule: ScheduleType = Field(
        default="seasonal",
        description="Cronograma que se presenta al comité: fixed, seasonal o seasonal_plan_b",
    )


class CapacityMonthModel(OutputModel):
    month: Month
    expected_surplus: float = Field(
        description="Excedente esperado del hogar ese mes (escenario normal); puede ser negativo"
    )
    max_installment: Soles = Field(description="Tope de cuota: SURPLUS_ALPHA × excedente")
    installment: Soles = Field(description="Cuota del cronograma propuesto")
    phase: CyclePhase


class CommitteeReportResponse(OutputModel):
    """Sustento para el comité de créditos: el texto y las cifras de las que sale."""

    text: str = Field(description="Sustento en 2 a 4 párrafos, listo para copiar")
    origin: Literal["llm", "template"]
    chosen_schedule: ScheduleType
    cycle: BusinessCycleModel
    capacity: list[CapacityMonthModel] = Field(
        description="Mes por mes: excedente, cuota máxima y cuota propuesta"
    )
    zone_main_activity: str | None = Field(
        description="Actividad principal de la zona según el padrón SUNAT; null si la zona "
        "tiene pocas empresas identificadas o los datos son de demostración"
    )
    sources: list[str] = Field(description="De dónde sale cada parte del sustento")
