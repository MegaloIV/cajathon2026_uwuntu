# Reparto del backend

**Equipo backend:** Jeffry y Matías. El frontend (React) lo hace otro equipo y consume nuestra API.

| | Responsable | Detalle |
| --- | --- | --- |
| **Plataforma, datos e integración**: API, esquemas, Supabase, ETL, DuckDB, agente LLM, Docker y VPS | **Jeffry** | [`jeffry.md`](jeffry.md) |
| **Motor de cálculo**: escenarios, flujo, simulación, optimizador, plan B, métricas, cartera | **Matías** | [`matias.md`](matias.md) |

**Sirve para cualquier negocio, formal o informal**, no para un caso fijo: los giros (rubros) y las zonas (distritos) salen del **padrón SUNAT** como contexto agregado, el cliente no necesita RUC, y el motor debe dar cronogramas válidos para cualquier combinación giro × zona del catálogo.

**Tras la entrevista con el mentor** ([docs/entrevista-mentor.md](../entrevista-mentor.md)): el Niño no baja las cuotas del cronograma base (va en el plan B, solo en zonas de alto riesgo); se agregan el período de gracia, la capacidad de pago del hogar, la alerta temprana y la planificación para gerentes regionales.

**Tras la entrevista con el experto financiero** ([docs/entrevista-experto-financiero.md](../entrevista-experto-financiero.md)): el plan B **se ofrece y el cliente lo acepta**, nunca se activa solo; la cuota máxima baja a 30–40 % del saldo neto (`SURPLUS_ALPHA=0.40`, tras validarlo); el excedente descuenta las **cuotas de otros créditos** (`other_debt_payments`, cambio de contrato); y queda propuesto un **simulador de reprogramación y refinanciamiento** para créditos que ya existen.

**Tras la entrevista sobre el ciclo del negocio** ([docs/entrevista-ciclo-negocio.md](../entrevista-ciclo-negocio.md)): lo que evalúa el asesor es **un punto del ciclo del cliente**, no su promedio, así que el ingreso se ancla al mes de la evaluación (`evaluation_month`, campo opcional de `ClientProfile`, hecho el 04/12/2026); la respuesta muestra **en qué fase del ciclo está** el cliente; la **actividad principal de la zona** entra en la temporada del cliente (hecho, `DataContext.zone_season`); el asesor necesita un **sustento para el comité de créditos**; y un cambio que el cliente no quiere se puede **revertir**. El factor de capacidad por producto (0.7 del disponible en el ejemplo, 30–40 % del saldo neto según el experto) queda como pregunta para la Caja.

La idea: **Matías construye el motor como funciones puras** (sin FastAPI ni base de datos) y **Jeffry le da los datos y lo expone en la API**. Se tocan en un solo punto, el contrato de la sección 2, y cada uno puede avanzar sin esperar al otro.

Referencias: [README del repositorio](../../README.md) (plan y contrato de la API), [STACK.md](../../STACK.md) (tecnologías y reglas), [entorno.md](../entorno.md) (variables).

---

## 1. Quién es dueño de qué

Cada carpeta tiene un **dueño**: es quien la cambia. Si el otro necesita tocarla, avisa primero en el grupo. Así casi no hay conflictos de git.

| Ruta | Dueño |
| --- | --- |
| `backend/app/domain/` (salvo `contract.py`) y `backend/tests/domain/` | **Matías** |
| `backend/app/domain/contract.py` | **Compartido**: cualquier cambio lo aprueban los dos |
| `backend/app/main.py`, `config.py`, `api/`, `schemas/`, `db/`, `datasets/`, `agent/` | **Jeffry** |
| `backend/scripts/`, `backend/data/`, `database/`, `supabase/` | **Jeffry** |
| `backend/pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `.env.equipo` | **Jeffry** (Matías avisa si necesita una dependencia) |
| `backend/tests/api/`, `backend/tests/datasets/` | **Jeffry** |

## 2. Contrato entre el motor y la API

Vive en `backend/app/domain/contract.py` y se acuerda **en el bloque 0**, antes de escribir el resto. Son dataclasses, sin FastAPI ni Pydantic, para que el motor se pruebe solo y se use desde un notebook.

```python
# backend/app/domain/contract.py  (borrador: ajustarlo juntos en el bloque 0)
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

import numpy as np

Scenario = Literal["normal", "heavy_rains", "strong_nino", "extreme_nino"]
EnfenStatus = Literal["inactive", "watch", "alert"]
ScheduleType = Literal["fixed", "seasonal", "seasonal_plan_b"]
RestructuringKind = Literal["reschedule", "refinance"]
GraceType = Literal["full", "partial"]        # total: no paga; parcial: solo intereses
AlertLevel = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class ClientProfile:                    # salida del agente LLM o del formulario manual
    strong_months: list[int]            # 1..12
    weak_months: list[int]
    no_income_months: list[int]        # ciclo productivo (p. ej. siembra → cosecha); [] si no aplica
    typical_monthly_income: float
    fixed_expenses: float
    other_household_income: float = 0.0   # capacidad de pago del hogar (p. ej. negocio del cónyuge)
    other_debt_payments: float = 0.0      # cuotas de créditos en otras entidades (experto)
    evaluation_month: int | None = None   # mes (1..12) del ingreso evaluado; None: el ingreso es el promedio


@dataclass(frozen=True)
class LoanRequest:                        # lo que ingresa el analista
    business_type: str
    zone: str
    amount: float
    term_months: int
    annual_rate: float
    start_month: date
    profile: ClientProfile


@dataclass(frozen=True)
class DataContext:                    # lo arma Jeffry al arrancar la API; el motor solo lo lee
    seasonality: dict[str, np.ndarray]           # giro -> 12 factores mensuales (promedio 1.0)
    zone_exposure: dict[str, float]               # zona -> 0..1 (peligro de inundación/huaico)
    supplier_business_type: dict[str, str]                 # giro -> giro proveedor (contagio)
    shock: dict[str, dict[str, float]]              # escenario -> giro -> caída proporcional del ingreso
    zone_monthly_risk: dict[str, np.ndarray]          # zona -> 12 probabilidades de impacto climático por mes
    base_probabilities: dict[str, float]                     # escenario -> probabilidad base (ICEN)
    enfen_adjustment: dict[str, dict[str, float]]       # estado ENFEN -> escenario -> multiplicador
    zone_season: dict[str, ZoneSeason] = field(default_factory=dict)   # zona -> temporada de su actividad principal
    income_volatility: dict[str, tuple[float, float]] = field(default_factory=dict)   # giro -> (sigma_month, sigma_year) escalados por sector; vacío: constantes de simulation.py


@dataclass(frozen=True)
class Parameters:                       # de .env: LATE_EPSILON, SURPLUS_ALPHA, TOTAL_COST_CAP, SEED
    late_epsilon: float
    surplus_alpha: float
    capacity_beta: float               # cuota mínima como % del excedente en meses con ingreso
    zone_alert_threshold: float           # desde aquí la zona activa plan B y alerta temprana
    total_cost_cap: float
    seed: int
    n_paths: int = 1000


@dataclass(frozen=True)
class GracePeriod:
    kind: GraceType
    months: list[str]                    # "YYYY-MM"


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
class PlanB:                            # de reserva: no cambia el cronograma hasta que haya disparador
    trigger: str
    zone: str
    activatable_months: list[str]         # temporada de lluvias dentro del plazo
    minimum_installment: float
    recovery_months: list[str]       # "YYYY-MM"
    installments_if_accepted: list[tuple[str, float]] = field(default_factory=list)


@dataclass(frozen=True)
class EarlyWarning:                   # recomendación al asesor; nunca niega el crédito
    level: AlertLevel
    risk_months: list[str]
    max_recommended_term: int          # para terminar de pagar antes de la temporada de riesgo
    recommendation: str


@dataclass(frozen=True)
class Schedule:
    kind: ScheduleType
    installments: list[tuple[str, float, bool]]   # ("YYYY-MM", monto, solo_intereses)
    grace_period: GracePeriod | None
    lender_pv: float
    client_total_cost: float
    p_late: dict[str, float]          # escenario -> probabilidad
    p_late_weighted: float
    p_payment_pressure: dict[str, float]  # escenario -> probabilidad (alguna cuota > excedente del mes)
    p_payment_pressure_weighted: float
    plan_b: PlanB | None
    recovery_time_months: int | None = None


@dataclass(frozen=True)
class ScheduleResult:
    scenarios: dict[str, float]
    enfen_status: EnfenStatus
    early_warning: EarlyWarning | None
    schedules: list[Schedule]       # siempre 3: fijo, estacional, estacional_plan_b
    notices: list[str]                   # p. ej. "se relajó ε a 0.15 porque no había solución"


@dataclass(frozen=True)
class PortfolioScheduleResult:
    """Indicadores agregados de un tipo de cronograma en la cartera."""

    kind: ScheduleType
    pct_late: float
    refinancings_avoided: int
    total_lender_pv: float


@dataclass(frozen=True)
class PortfolioResult:
    """Backtest de los clientes válidos bajo un escenario climático."""

    scenario: Scenario
    n_clients: int
    results: list[PortfolioScheduleResult]
    notices: list[str]


@dataclass(frozen=True)
class ZoneMonthPlan:                      # una fila de la vista de planificación regional
    zone: str
    month: str                            # "YYYY-MM"
    risk: float                       # probabilidad de impacto climático
    exposed_portfolio: float             # saldo de la cartera en la zona y rubros expuestos
    lending_target_factor: float       # 1.0 = meta normal; 0.2 = bajar la meta al 20 %
    collection_weight: float                # 0..1: cuánto del esfuerzo del asesor va a cobranza


# Las funciones que la API llama (las implementa Matías):
def reschedule(outstanding_principal: float, annual_rate: float, affordable_installment: float, start_month: date, max_term_months: int = 60) -> RestructuringOption: ...
def refinance(total_debt: float, annual_rate: float, term_months: int, start_month: date, grace_months: int = 0, grace_kind: GraceType = "full") -> RestructuringOption: ...
def simulate_restructuring(outstanding_principal: float, total_debt: float, annual_rate: float, affordable_installment: float, refinance_term_months: int, start_month: date, grace_months: int = 0, grace_kind: GraceType = "full") -> list[RestructuringOption]: ...
def scenario_probabilities(status: EnfenStatus, ctx: DataContext) -> dict[str, float]: ...
def generate_schedules(req: LoanRequest, status: EnfenStatus, ctx: DataContext, p: Parameters) -> ScheduleResult: ...
def simulate_portfolio(portfolio: list[LoanRequest], scenario: Scenario, status: EnfenStatus, ctx: DataContext, p: Parameters, n_paths: int = 200) -> PortfolioResult: ...
def plan_zones(portfolio: list[LoanRequest], status: EnfenStatus, ctx: DataContext, p: Parameters, start: date, months: int = 12) -> list[ZoneMonthPlan]: ...
```

**Reglas del contrato:**
- Jeffry convierte `ScheduleResult` al esquema Pydantic de la API (sección 4 del README). El motor nunca devuelve JSON.
- Mientras el motor no esté listo, Jeffry usa un **`DataContext` y un `ScheduleResult` de prueba** con la misma forma. Mientras los datos no estén listos, Matías usa un **`DataContext` sintético** en sus tests (fixture compartida en `backend/tests/conftest.py`).
- **Cobertura total:** todo giro y toda zona del catálogo SUNAT tienen estacionalidad, exposición, riesgo por mes y golpe en el `DataContext` (lo garantiza Jeffry; un giro sin serie propia usa la de su sector BCRP). El motor nunca recibe un giro o una zona sin datos.
- **Privacidad:** el `DataContext` solo tiene datos de SUNAT **agregados por zona y rubro**. Nunca un RUC ni una razón social.
- Cambiar `contract.py` = acordado por los dos antes del commit.

## 3. Bloques y puntos de integración

Se trabaja en este orden. **No se pasa al siguiente bloque sin cerrar el punto de integración del anterior.**

| Bloque | Jeffry | Matías | ✅ Punto de integración |
| --- | --- | --- | --- |
| **0 · Esqueleto** | Proyecto uv, FastAPI con `/health` y **todos los endpoints con mocks**, esquemas Pydantic, `.env`, Docker | `contract.py` (con Jeffry), cuota fija (método francés), VP, fixture `DataContext` sintético | El frontend consume los mocks. `contract.py` acordado. Los dos proyectos pasan ruff, pyright y pytest |
| **1 · Funcionalidad crítica** | Padrón SUNAT → catálogos de giros y zonas, estacionalidad para **todos** los giros (BCRP), estado ENFEN en Supabase + fallback, `DataContext` real al arrancar, conectar `POST /schedules` y `PUT /enfen/status` al motor | Escenarios por estado ENFEN, flujo del hogar, simulación Monte Carlo, optimizador estacional (escenario normal), `generate_schedules` | **`POST /schedules` real de punta a punta en menos de 5 s, y cambiar el ENFEN recalcula. Esto asegura el 3/5** |
| **2 · Demo completa** | Agente LLM (perfil con hogar y ciclo productivo, con respaldo), exposición SUNAT × CENEPRED (GeoJSON) y **riesgo por zona × mes**, cartera sintética en Supabase, endpoint `GET /planning/zones`, guardar evaluaciones, despliegue en el VPS | **Período de gracia**, plan B por zona, **alerta temprana**, backtest de cartera con refinanciaciones evitadas, **planificación regional**, validar el motor en todos los giros × zonas y elegir los casos de demo | **Ensayo completo de los 4 puntos de la demo** contra el VPS |
| **3 · Si sobra tiempo** | Lluvia PISCO (ETL), datos de contagio por rubro proveedor (hecho el 04/12/2026) | Modelo bayesiano con PyMC (fuera de línea, hecho el 04/12/2026), calibración con años análogos | — |

**Si uno termina antes:** toma la siguiente tarea del otro marcada como 🔁 en su archivo, avisando primero en el grupo.

## 4. Cómo trabajamos

- **Se trabaja en `main`**, que debe funcionar siempre para la demo: commits pequeños, `git pull --rebase` antes de cada push y los checks pasando.
- **Revisión cruzada:** cada uno lee los commits del otro al hacer pull, y comenta en el grupo lo que vea raro. Así los dos conocen todo el código antes de la demo.
- **Convenciones de código:** [`backend/CONVENCIONES.md`](../../backend/CONVENCIONES.md).
- **Commits:** `<tipo>(<ámbito>): <descripción>`, por ejemplo `feat(motor): agrega restricción de VP` ([AGENTS.md](../../AGENTS.md#commits)).
- **Hooks:** cada uno ejecuta una vez `git config core.hooksPath .githooks` en su clon.
- **Terminado** significa: tests pasando, `ruff check`, `ruff format` y `pyright` sin errores, y subido a `main`.
- **Variables nuevas:** se agregan a `.env.equipo` con dotenvx y se avisa en el grupo ([entorno.md](../entorno.md)).
- **Bloqueos:** si una tarea depende del otro y no está, se usa el mock o la fixture del contrato y se sigue. Nunca se espera.
