# Reparto del backend

**Equipo backend:** Jeffry y Matías. El frontend (React) lo hace otro equipo y consume nuestra API.

| | Responsable | Detalle |
| --- | --- | --- |
| **Plataforma, datos e integración**: API, esquemas, Supabase, ETL, DuckDB, agente LLM, Docker y VPS | **Jeffry** | [`jeffry.md`](jeffry.md) |
| **Motor de cálculo**: escenarios, flujo, simulación, optimizador, plan B, métricas, cartera | **Matías** | [`matias.md`](matias.md) |

**Sirve para cualquier empresa**, no para un caso fijo: los giros (rubros) y las zonas (distritos) salen del **padrón SUNAT**, y el motor debe dar cronogramas válidos para cualquier combinación giro × zona del catálogo.

La idea: **Matías construye el motor como funciones puras** (sin FastAPI ni base de datos) y **Jeffry le da los datos y lo expone en la API**. Se tocan en un solo punto, el contrato de la sección 2, y cada uno puede avanzar sin esperar al otro.

Referencias: [README del repositorio](../../README.md) (plan y contrato de la API), [STACK.md](../../STACK.md) (tecnologías y reglas), [entorno.md](../entorno.md) (variables).

---

## 1. Quién es dueño de qué

Cada carpeta tiene un **dueño**: es quien la cambia. El otro puede proponer cambios por PR, pero no los mezcla sin su aprobación. Así casi no hay conflictos de git.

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
TipoCronograma = Literal["fijo", "flexible", "flexible_plan_b"]


@dataclass(frozen=True)
class PerfilCliente:                    # salida del agente LLM o del formulario manual
    meses_fuertes: list[int]            # 1..12
    meses_flojos: list[int]
    ingreso_mensual_tipico: float
    gastos_fijos: float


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
    prob_base: dict[str, float]                     # escenario -> probabilidad base (ICEN)
    ajuste_enfen: dict[str, dict[str, float]]       # estado ENFEN -> escenario -> multiplicador


@dataclass(frozen=True)
class Parametros:                       # de .env: EPSILON_ATRASO, ALFA_EXCEDENTE, TOPE_COSTO_TOTAL, SEED
    epsilon_atraso: float
    alfa_excedente: float
    tope_costo_total: float
    seed: int
    n_trayectorias: int = 1000


@dataclass(frozen=True)
class PlanB:
    disparador: str
    cuota_minima: float
    meses_recuperacion: list[str]       # "YYYY-MM"


@dataclass(frozen=True)
class Cronograma:
    tipo: TipoCronograma
    cuotas: list[tuple[str, float]]     # ("YYYY-MM", monto)
    vp_caja: float
    costo_total_cliente: float
    p_atraso: dict[str, float]          # escenario -> probabilidad
    p_atraso_ponderada: float
    plan_b: PlanB | None


@dataclass(frozen=True)
class Resultado:
    escenarios: dict[str, float]
    estado_enfen: EstadoEnfen
    cronogramas: list[Cronograma]       # siempre 3: fijo, flexible, flexible_plan_b
    avisos: list[str]                   # p. ej. "se relajó ε a 0.15 porque no había solución"


# Las dos funciones que la API llama (las implementa Matías):
def probabilidades_escenarios(estado: EstadoEnfen, ctx: ContextoDatos) -> dict[str, float]: ...
def generar_cronogramas(sol: Solicitud, estado: EstadoEnfen, ctx: ContextoDatos, p: Parametros) -> Resultado: ...
```

**Reglas del contrato:**
- Jeffry convierte `Resultado` al esquema Pydantic de la API (sección 4 del README). El motor nunca devuelve JSON.
- Mientras el motor no esté listo, Jeffry usa un **`ContextoDatos` y un `Resultado` de prueba** con la misma forma. Mientras los datos no estén listos, Matías usa un **`ContextoDatos` sintético** en sus tests (fixture compartida en `backend/tests/conftest.py`).
- **Cobertura total:** todo giro y toda zona del catálogo SUNAT tienen estacionalidad, exposición y golpe en el `ContextoDatos` (lo garantiza Jeffry; un giro sin serie propia usa la de su sector BCRP). El motor nunca recibe un giro o una zona sin datos.
- **Privacidad:** el `ContextoDatos` solo tiene datos de SUNAT **agregados por zona y rubro**. Nunca un RUC ni una razón social.
- Cambiar `tipos.py` = PR aprobado por los dos.

## 3. Bloques y puntos de integración

Se trabaja en este orden. **No se pasa al siguiente bloque sin cerrar el punto de integración del anterior.**

| Bloque | Jeffry | Matías | ✅ Punto de integración |
| --- | --- | --- | --- |
| **0 · Esqueleto** | Proyecto uv, FastAPI con `/health` y **todos los endpoints con mocks**, esquemas Pydantic, `.env`, Docker | `tipos.py` (con Jeffry), cuota fija (método francés), VP, fixture `ContextoDatos` sintético | El frontend consume los mocks. `tipos.py` acordado. Los dos proyectos pasan ruff, pyright y pytest |
| **1 · Funcionalidad crítica** | Padrón SUNAT → catálogos de giros y zonas, estacionalidad para **todos** los giros (BCRP), estado ENFEN en Supabase + fallback, `ContextoDatos` real al arrancar, conectar `POST /cronogramas` y `PUT /enfen/estado` al motor | Escenarios por estado ENFEN, flujo simple, simulación Monte Carlo, optimizador, `generar_cronogramas` | **`POST /cronogramas` real de punta a punta en menos de 5 s, y cambiar el ENFEN recalcula. Esto asegura el 3/5** |
| **2 · Demo completa** | Agente LLM (perfil + explicación, con respaldo), exposición SUNAT × CENEPRED (GeoJSON), cartera sintética en Supabase, guardar evaluaciones, despliegue en el VPS | Plan B (disparador + recuperación), backtest de cartera, **validar el motor en todos los giros × zonas** y elegir los casos de demo | **Ensayo completo de los 4 puntos de la demo** contra el VPS |
| **3 · Si sobra tiempo** | Lluvia PISCO (ETL), datos de contagio por rubro proveedor | Modelo bayesiano con PyMC (fuera de línea), calibración con años análogos | — |

**Si uno termina antes:** toma la siguiente tarea del otro marcada como 🔁 en su archivo, avisando primero en el grupo.

## 4. Cómo trabajamos

- **Ramas:** `main` siempre funciona para la demo. Cada tarea en `feat/<pieza>` (`feat/optimizador`, `feat/etl-bcrp`) y un PR corto a `main`.
- **Revisión cruzada:** cada PR lo revisa **el otro**. El motor lo revisa Jeffry y la API la revisa Matías. Así los dos conocen todo el código antes de la demo.
- **Commits:** en español, en imperativo: `agrega restricción de VP al optimizador`.
- **Terminado** significa: tests pasando, `ruff check`, `ruff format` y `pyright` sin errores, PR aprobado y mezclado en `main`.
- **Variables nuevas:** se agregan a `.env.equipo` con dotenvx y se avisa en el grupo ([entorno.md](../entorno.md)).
- **Bloqueos:** si una tarea depende del otro y no está, se usa el mock o la fixture del contrato y se sigue. Nunca se espera.
