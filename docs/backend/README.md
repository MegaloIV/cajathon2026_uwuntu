# Reparto del backend

**Equipo backend:** Jeffry y Matías. El frontend (React) lo hace otro equipo y consume nuestra API.

| | Responsable | Detalle |
| --- | --- | --- |
| **Plataforma, datos e integración**: API, esquemas, Supabase, ETL, DuckDB, agente LLM, Docker y VPS | **Jeffry** | [`jeffry.md`](jeffry.md) |
| **Motor de cálculo**: escenarios, flujo, simulación, optimizador, plan B, métricas, cartera | **Matías** | [`matias.md`](matias.md) |

**Sirve para cualquier negocio, formal o informal**, no para un caso fijo: los giros (rubros) y las zonas (distritos) salen del **padrón SUNAT** como contexto agregado, el cliente no necesita RUC, y el motor debe dar cronogramas válidos para cualquier combinación giro × zona del catálogo.

**Tras la entrevista con el mentor** ([docs/entrevista-mentor.md](../entrevista-mentor.md)): el Niño no baja las cuotas del cronograma base (va en el plan B, solo en zonas de alto riesgo); se agregan el período de gracia, la capacidad de pago del hogar, la alerta temprana y la planificación para gerentes regionales.

La idea: **Matías construye el motor como funciones puras** (sin FastAPI ni base de datos) y **Jeffry le da los datos y lo expone en la API**. Se tocan en un solo punto, el contrato de la sección 2, y cada uno puede avanzar sin esperar al otro.

Referencias: [README del repositorio](../../README.md) (plan y contrato de la API), [STACK.md](../../STACK.md) (tecnologías y reglas), [entorno.md](../entorno.md) (variables).

---

## 1. Quién es dueño de qué

Cada carpeta tiene un **dueño**: es quien la cambia. Si el otro necesita tocarla, avisa primero en el grupo. Así casi no hay conflictos de git.

| Ruta | Dueño |
| --- | --- |
| `backend/app/domain/` (salvo `tipos.py`) y `backend/tests/domain/` | **Matías** |
| `backend/app/domain/tipos.py` | **Compartido**: cualquier cambio lo aprueban los dos |
| `backend/app/main.py`, `config.py`, `api/`, `schemas/`, `db/`, `datos/`, `agente/` | **Jeffry** |
| `backend/scripts/`, `backend/data/`, `database/`, `supabase/` | **Jeffry** |
| `backend/pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `.env.equipo` | **Jeffry** (Matías avisa si necesita una dependencia) |
| `backend/tests/api/`, `backend/tests/datos/` | **Jeffry** |

## 2. Contrato entre el motor y la API

Vive en `backend/app/domain/tipos.py` y se acuerda **en el bloque 0**, antes de escribir el resto. Son dataclasses, sin FastAPI ni Pydantic, para que el motor se pruebe solo y se use desde un notebook.

```python
# backend/app/domain/tipos.py  (borrador: ajustarlo juntos en el bloque 0)
from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np

Escenario = Literal["normal", "lluvias_fuertes", "nino_fuerte", "nino_extraordinario"]
EstadoEnfen = Literal["no_activo", "vigilancia", "alerta"]
TipoCronograma = Literal["fijo", "estacional", "estacional_plan_b"]
TipoGracia = Literal["total", "parcial"]        # total: no paga; parcial: solo intereses
NivelAlerta = Literal["baja", "media", "alta"]


@dataclass(frozen=True)
class PerfilCliente:                    # salida del agente LLM o del formulario manual
    meses_fuertes: list[int]            # 1..12
    meses_flojos: list[int]
    meses_sin_ingreso: list[int]        # ciclo productivo (p. ej. siembra → cosecha); [] si no aplica
    ingreso_mensual_tipico: float
    gastos_fijos: float
    otros_ingresos_hogar: float = 0.0   # capacidad de pago del hogar (p. ej. negocio del cónyuge)


@dataclass(frozen=True)
class Solicitud:                        # lo que ingresa el analista
    giro: str
    zona: str
    monto: float
    plazo_meses: int
    tea: float
    mes_inicio: date
    perfil: PerfilCliente


@dataclass(frozen=True)
class ContextoDatos:                    # lo arma Jeffry al arrancar la API; el motor solo lo lee
    estacionalidad: dict[str, np.ndarray]           # giro -> 12 factores mensuales (promedio 1.0)
    exposicion_zona: dict[str, float]               # zona -> 0..1 (peligro de inundación/huaico)
    rubro_proveedor: dict[str, str]                 # giro -> giro proveedor (contagio)
    golpe: dict[str, dict[str, float]]              # escenario -> giro -> caída proporcional del ingreso
    riesgo_zona_mes: dict[str, np.ndarray]          # zona -> 12 probabilidades de impacto climático por mes
    prob_base: dict[str, float]                     # escenario -> probabilidad base (ICEN)
    ajuste_enfen: dict[str, dict[str, float]]       # estado ENFEN -> escenario -> multiplicador


@dataclass(frozen=True)
class Parametros:                       # de .env: EPSILON_ATRASO, ALFA_EXCEDENTE, TOPE_COSTO_TOTAL, SEED
    epsilon_atraso: float
    alfa_excedente: float
    beta_capacidad: float               # cuota mínima como % del excedente en meses con ingreso
    umbral_alerta_zona: float           # desde aquí la zona activa plan B y alerta temprana
    tope_costo_total: float
    seed: int
    n_trayectorias: int = 1000


@dataclass(frozen=True)
class PeriodoGracia:
    tipo: TipoGracia
    meses: list[str]                    # "YYYY-MM"


@dataclass(frozen=True)
class PlanB:                            # de reserva: no cambia el cronograma hasta que haya disparador
    disparador: str
    zona: str
    meses_activables: list[str]         # temporada de lluvias dentro del plazo
    cuota_minima: float
    meses_recuperacion: list[str]       # "YYYY-MM"


@dataclass(frozen=True)
class AlertaTemprana:                   # recomendación al asesor; nunca niega el crédito
    nivel: NivelAlerta
    meses_riesgo: list[str]
    plazo_max_recomendado: int          # para terminar de pagar antes de la temporada de riesgo
    recomendacion: str


@dataclass(frozen=True)
class Cronograma:
    tipo: TipoCronograma
    cuotas: list[tuple[str, float, bool]]   # ("YYYY-MM", monto, solo_intereses)
    periodo_gracia: PeriodoGracia | None
    vp_caja: float
    costo_total_cliente: float
    p_atraso: dict[str, float]          # escenario -> probabilidad
    p_atraso_ponderada: float
    plan_b: PlanB | None


@dataclass(frozen=True)
class Resultado:
    escenarios: dict[str, float]
    estado_enfen: EstadoEnfen
    alerta_temprana: AlertaTemprana | None
    cronogramas: list[Cronograma]       # siempre 3: fijo, estacional, estacional_plan_b
    avisos: list[str]                   # p. ej. "se relajó ε a 0.15 porque no había solución"


@dataclass(frozen=True)
class PlanZonaMes:                      # una fila de la vista de planificación regional
    zona: str
    mes: str                            # "YYYY-MM"
    riesgo: float                       # probabilidad de impacto climático
    cartera_expuesta: float             # saldo de la cartera en la zona y rubros expuestos
    factor_meta_colocacion: float       # 1.0 = meta normal; 0.2 = bajar la meta al 20 %
    peso_cobranza: float                # 0..1: cuánto del esfuerzo del asesor va a cobranza


# Las funciones que la API llama (las implementa Matías):
def probabilidades_escenarios(estado: EstadoEnfen, ctx: ContextoDatos) -> dict[str, float]: ...
def generar_cronogramas(sol: Solicitud, estado: EstadoEnfen, ctx: ContextoDatos, p: Parametros) -> Resultado: ...
def planificar_zonas(cartera: list[Solicitud], estado: EstadoEnfen, ctx: ContextoDatos, p: Parametros) -> list[PlanZonaMes]: ...
```

**Reglas del contrato:**
- Jeffry convierte `Resultado` al esquema Pydantic de la API (sección 4 del README). El motor nunca devuelve JSON.
- Mientras el motor no esté listo, Jeffry usa un **`ContextoDatos` y un `Resultado` de prueba** con la misma forma. Mientras los datos no estén listos, Matías usa un **`ContextoDatos` sintético** en sus tests (fixture compartida en `backend/tests/conftest.py`).
- **Cobertura total:** todo giro y toda zona del catálogo SUNAT tienen estacionalidad, exposición, riesgo por mes y golpe en el `ContextoDatos` (lo garantiza Jeffry; un giro sin serie propia usa la de su sector BCRP). El motor nunca recibe un giro o una zona sin datos.
- **Privacidad:** el `ContextoDatos` solo tiene datos de SUNAT **agregados por zona y rubro**. Nunca un RUC ni una razón social.
- Cambiar `tipos.py` = acordado por los dos antes del commit.

## 3. Bloques y puntos de integración

Se trabaja en este orden. **No se pasa al siguiente bloque sin cerrar el punto de integración del anterior.**

| Bloque | Jeffry | Matías | ✅ Punto de integración |
| --- | --- | --- | --- |
| **0 · Esqueleto** | Proyecto uv, FastAPI con `/health` y **todos los endpoints con mocks**, esquemas Pydantic, `.env`, Docker | `tipos.py` (con Jeffry), cuota fija (método francés), VP, fixture `ContextoDatos` sintético | El frontend consume los mocks. `tipos.py` acordado. Los dos proyectos pasan ruff, pyright y pytest |
| **1 · Funcionalidad crítica** | Padrón SUNAT → catálogos de giros y zonas, estacionalidad para **todos** los giros (BCRP), estado ENFEN en Supabase + fallback, `ContextoDatos` real al arrancar, conectar `POST /cronogramas` y `PUT /enfen/estado` al motor | Escenarios por estado ENFEN, flujo del hogar, simulación Monte Carlo, optimizador estacional (escenario normal), `generar_cronogramas` | **`POST /cronogramas` real de punta a punta en menos de 5 s, y cambiar el ENFEN recalcula. Esto asegura el 3/5** |
| **2 · Demo completa** | Agente LLM (perfil con hogar y ciclo productivo, con respaldo), exposición SUNAT × CENEPRED (GeoJSON) y **riesgo por zona × mes**, cartera sintética en Supabase, endpoint `GET /planificacion/zonas`, guardar evaluaciones, despliegue en el VPS | **Período de gracia**, plan B por zona, **alerta temprana**, backtest de cartera con refinanciaciones evitadas, **planificación regional**, validar el motor en todos los giros × zonas y elegir los casos de demo | **Ensayo completo de los 4 puntos de la demo** contra el VPS |
| **3 · Si sobra tiempo** | Lluvia PISCO (ETL), datos de contagio por rubro proveedor | Modelo bayesiano con PyMC (fuera de línea), calibración con años análogos | — |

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
