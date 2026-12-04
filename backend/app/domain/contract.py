"""Contrato entre el motor de cálculo (domain/) y la API.

Archivo compartido: cualquier cambio lo aprueban Jeffry y Matías por PR
(docs/backend/README.md, sección 2). Son dataclasses sin FastAPI ni Pydantic
para que el motor se pruebe solo y se pueda usar desde un notebook.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

import numpy as np

Scenario = Literal["normal", "heavy_rains", "strong_nino", "extreme_nino"]
EnfenStatus = Literal["inactive", "watch", "alert"]
ScheduleType = Literal["fixed", "seasonal", "seasonal_plan_b"]
RestructuringKind = Literal["reschedule", "refinance"]
GraceType = Literal["full", "partial"]  # total: no paga; parcial: solo intereses
AlertLevel = Literal["low", "medium", "high"]

SCENARIOS: tuple[Scenario, ...] = (
    "normal",
    "heavy_rains",
    "strong_nino",
    "extreme_nino",
)


@dataclass(frozen=True)
class ClientProfile:
    """Salida del agente LLM o del formulario manual."""

    strong_months: list[int]  # 1..12
    weak_months: list[int]
    # ciclo productivo (p. ej. siembra → cosecha); [] si no aplica
    no_income_months: list[int]
    typical_monthly_income: float
    fixed_expenses: float
    # capacidad de pago del hogar (p. ej. negocio del cónyuge)
    other_household_income: float = 0.0
    # cuotas mensuales de créditos en otras entidades (entrevista con el experto)
    other_debt_payments: float = 0.0
    # Mes del año (1..12) al que corresponde typical_monthly_income: el asesor evalúa un
    # punto del ciclo, no el promedio (entrevista del ciclo del negocio, decisión 1).
    # None: el ingreso es el promedio de los meses con ingreso.
    evaluation_month: int | None = None


@dataclass(frozen=True)
class LoanRequest:
    """Lo que ingresa el analista."""

    business_type: str
    zone: str
    amount: float
    term_months: int
    annual_rate: float
    start_month: date
    profile: ClientProfile
    # Eventos esperados (evaluación cualitativa del experto: un embarazo, una obra frente al
    # negocio): ("YYYY-MM", factor) multiplica el ingreso del negocio de ese mes del plazo
    # (0.7 = −30 %). Varios en el mismo mes se multiplican; fuera del plazo no cuentan.
    income_adjustments: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class ZoneSeason:
    """Temporada de la actividad principal de una zona (padrón SUNAT)."""

    seasonality: np.ndarray  # 12 factores (enero..diciembre), promedio 1
    main_sector: str | None  # sector BCRP de la actividad principal; None sin empresas
    hhi: float  # concentración de la mezcla de giros, 0..1
    reliable: bool  # False con pocas empresas: la mezcla no es representativa


@dataclass(frozen=True)
class DataContext:
    """Lo arma la API al arrancar; el motor solo lo lee."""

    # giro -> 12 factores mensuales (promedio 1.0)
    seasonality: dict[str, np.ndarray]
    zone_exposure: dict[str, float]  # zona -> 0..1 (peligro de inundación/huaico)
    supplier_business_type: dict[str, str]  # giro -> giro proveedor (contagio)
    # escenario -> giro -> caída proporcional del ingreso
    shock: dict[str, dict[str, float]]
    # zona -> 12 probabilidades de impacto por mes
    zone_monthly_risk: dict[str, np.ndarray]
    base_probabilities: dict[str, float]  # escenario -> probabilidad base (ICEN)
    # estado ENFEN -> escenario -> multiplicador
    enfen_adjustment: dict[str, dict[str, float]]
    # zona -> temporada de su actividad principal; vacío: solo cuenta la temporada del giro
    zone_season: dict[str, ZoneSeason] = field(default_factory=dict)
    # giro -> (sigma_month, sigma_year): desvíos del log del ingreso de un negocio del giro, con
    # el nivel de simulation.py escalado por la volatilidad relativa del sector (la calcula
    # datasets/context.py desde scripts/bayes_seasonality.py); vacío o giro ausente: las
    # constantes SIGMA_MONTH y SIGMA_YEAR de simulation.py
    income_volatility: dict[str, tuple[float, float]] = field(default_factory=dict)


@dataclass(frozen=True)
class Parameters:
    """De .env: LATE_EPSILON, SURPLUS_ALPHA, CAPACITY_BETA, ZONE_ALERT_THRESHOLD,
    TOTAL_COST_CAP, SEED."""

    late_epsilon: float
    surplus_alpha: float
    capacity_beta: float  # cuota mínima como % del excedente en meses con ingreso
    zone_alert_threshold: float  # desde aquí la zona activa plan B y alerta temprana
    total_cost_cap: float
    seed: int
    n_paths: int = 1000


@dataclass(frozen=True)
class GracePeriod:
    kind: GraceType
    months: list[str]  # "YYYY-MM"


@dataclass(frozen=True)
class RestructuringOption:
    """Alternativa simulada, sujeta a evaluación y aceptación del cliente."""

    kind: RestructuringKind
    installments: list[tuple[str, float, bool]]
    term_months: int
    regular_installment: float
    grace_period: GracePeriod | None
    client_total_cost: float
    lender_pv: float
    recovery_time_months: int | None
    notices: list[str]


@dataclass(frozen=True)
class PlanB:
    """De reserva: requiere disparador y aceptación del cliente para aplicarse."""

    trigger: str
    zone: str
    activatable_months: list[str]  # temporada de lluvias dentro del plazo
    minimum_installment: float
    recovery_months: list[str]  # "YYYY-MM"
    installments_if_accepted: list[tuple[str, float]] = field(default_factory=list)


@dataclass(frozen=True)
class EarlyWarning:
    """Recomendación al asesor; nunca niega el crédito."""

    level: AlertLevel
    risk_months: list[str]
    max_recommended_term: int  # para terminar de pagar antes de la temporada de riesgo
    recommendation: str


@dataclass(frozen=True)
class Schedule:
    kind: ScheduleType
    installments: list[tuple[str, float, bool]]  # ("YYYY-MM", monto, interest_only)
    grace_period: GracePeriod | None
    lender_pv: float
    client_total_cost: float
    p_late: dict[str, float]  # escenario -> probabilidad
    p_late_weighted: float
    plan_b: PlanB | None
    recovery_time_months: int | None = None
    # Presión de pago: probabilidad de que alguna cuota supere el excedente de ese mes (sin
    # ahorro previo); es el riesgo de "ruletear". Complementa a p_late, que cuenta la caja
    # acumulada.
    p_payment_pressure: dict[str, float] = field(default_factory=dict)  # escenario -> prob.
    p_payment_pressure_weighted: float = 0.0


@dataclass(frozen=True)
class ScheduleResult:
    scenarios: dict[str, float]
    enfen_status: EnfenStatus
    early_warning: EarlyWarning | None
    schedules: list[Schedule]  # siempre 3: fijo, estacional, estacional_plan_b
    notices: list[str]  # p. ej. "se relajó ε a 0.15 porque no había solución"


@dataclass(frozen=True)
class PortfolioScheduleResult:
    """Indicadores agregados de un tipo de cronograma en la cartera."""

    kind: ScheduleType
    pct_late: float
    refinancings_avoided: int
    total_lender_pv: float
    pct_payment_pressure: float = 0.0


@dataclass(frozen=True)
class PortfolioResult:
    """Backtest de los clientes válidos bajo un escenario climático."""

    scenario: Scenario
    n_clients: int
    results: list[PortfolioScheduleResult]
    notices: list[str]


@dataclass(frozen=True)
class ZoneMonthPlan:
    """Una fila de la vista de planificación regional."""

    zone: str
    month: str  # "YYYY-MM"
    risk: float  # probabilidad de impacto climático
    exposed_portfolio: float  # saldo de la cartera en la zona y rubros expuestos
    lending_target_factor: float  # 1.0 = meta normal; 0.2 = bajar la meta al 20 %
    collection_weight: float  # 0..1: cuánto del esfuerzo del asesor va a cobranza
