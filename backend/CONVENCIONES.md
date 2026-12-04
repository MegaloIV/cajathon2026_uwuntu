# Convenciones del backend

Reglas para escribir código en `backend/`, para personas y agentes de IA. Las tecnologías y sus versiones están en [STACK.md](../STACK.md); el reparto de tareas, en [docs/backend/](../docs/backend/README.md); las reglas comunes del repositorio (commits, secretos), en [AGENTS.md](../AGENTS.md).

**La mayoría de estas reglas las revisan las herramientas solas.** Lo que no se puede automatizar está marcado con 👁 y se cuida al revisar los commits del otro.

---

## 1. Comandos

Todo se ejecuta desde `backend/` con **uv**: no se usa `pip` ni se activa el entorno a mano.

```bash
uv sync                                   # instala dependencias (incluye el grupo dev)
uv run uvicorn app.main:app --reload      # API en http://localhost:8000/docs
uv run pytest                             # tests (-m "not lento" para saltar los lentos)
uv run ruff format .                      # formatea
uv run ruff check --fix .                 # lint y arreglos automáticos
uv run pyright                            # tipos
uv add <paquete>                          # dependencia nueva (actualiza pyproject.toml y uv.lock)
uv add --group etl <paquete>              # dependencia solo para los scripts de ETL
```

**Antes de cada commit** (el hook ya corre ruff; esto es la revisión completa):
```bash
uv run ruff format . && uv run ruff check --fix . && uv run pyright && uv run pytest
```

## 2. Qué revisa cada herramienta

| Herramienta | Dónde corre | Qué revisa |
| --- | --- | --- |
| **ruff format** | hook + CI | Formato: líneas de 100, comillas dobles, imports ordenados |
| **ruff check** | hook + CI | Errores comunes, nombres, sintaxis moderna, seguridad (SQL con f-strings), `print`, `os.environ`, código comentado, NumPy, FastAPI, pytest, **imports prohibidos por capa** |
| **pyright** (`standard`) | CI | Tipos; en `app/` todo parámetro debe estar anotado |
| **pytest** | CI | Tests, incluidas las garantías del motor |
| **revisar-secretos** | hook + CI | Secretos, `.env`, `.env.keys`, configuración de IA, variables sin cifrar en `.env.equipo` |
| **commit-msg** | hook | Formato del mensaje (ver AGENTS.md) |

Configuración: `pyproject.toml` (`[tool.ruff]`, `[tool.pyright]`, `[tool.pytest]`) y `app/domain/ruff.toml` (imports prohibidos en el motor). Para ver por qué ruff marca algo: `uv run ruff rule <código>`, por ejemplo `uv run ruff rule TID251`.

**No silenciar reglas a mano.** Un `# noqa` o `# type: ignore` solo con el código de la regla y un motivo: `# noqa: S608  # la tabla viene de una lista fija`. Si una regla molesta en todo el proyecto, se discute y se cambia en `pyproject.toml`.

## 3. Estructura y capas

```text
backend/
├── app/
│   ├── main.py        # crea la app FastAPI y monta los routers
│   ├── config.py      # Settings (pydantic-settings): ÚNICO módulo que lee variables de entorno
│   ├── api/           # endpoints: validan con schemas/ y llaman a domain/, db/ o datasets/
│   ├── schemas/       # modelos Pydantic: contrato con el frontend (OpenAPI)
│   ├── domain/        # motor de cálculo puro (contract.py = contrato motor ↔ API; engine.py = entrada)
│   ├── db/            # Supabase con psycopg: pool y consultas SQL
│   ├── datasets/      # carga al arrancar: catálogo DuckDB, Parquet, fallback → DataContext
│   └── agent/         # LLM: perfil y explicación, con respaldo si falla
├── scripts/           # ETL: un script por fuente → data/processed/*.parquet
├── data/              # raw/ (no se versiona), processed/, fallback/, duckdb/ (no se versiona)
└── tests/             # espejo de app/: tests/domain/test_optimizer.py ↔ app/domain/optimizer.py
```

**Quién puede importar a quién** (lo de `domain/` lo bloquea ruff con `TID251`):

| Capa | Puede importar | Nunca importa |
| --- | --- | --- |
| `domain/` | NumPy, SciPy, la biblioteca estándar, otros módulos de `domain/` | FastAPI, Pydantic, psycopg, DuckDB, el SDK del LLM, `app.config` ni ninguna otra capa de `app` |
| `api/` | `schemas/`, `domain/`, `db/`, `datasets/`, `agent/`, `config` | — |
| `db/` | psycopg, `domain.contract`, `config` | `api/`, `datasets/`, `agent/` |
| `datasets/`, `agent/` | `db/`, `domain.contract`, `config` | `api/` |
| `schemas/` | Pydantic, `domain.contract` (solo para convertir) | `api/`, `db/` |

- **`domain/` es puro:** recibe todo por parámetro (datos, parámetros, semilla) y devuelve dataclasses de `contract.py`.
- **`api/` no tiene lógica de negocio** 👁: si un endpoint pasa de unas 20 líneas, la lógica va a otra capa.
- **La conversión se hace en el borde:** `api/` convierte el esquema Pydantic → dataclass de `contract.py` → motor → dataclass → esquema Pydantic.

```python
# ✗ en domain/: el motor no lee configuración ni datos
from app.config import settings
epsilon = settings.late_epsilon

# ✓ el motor recibe todo por parámetro
def optimize_seasonal(..., p: Parameters) -> ScheduleSolution:
    eps = p.late_epsilon
```

## 4. Estilo de código

- **Idioma** 👁: **todo el código va en inglés**: clases, funciones, variables, módulos, archivos, campos de los esquemas (el JSON de la API), valores de los `Literal`, rutas de la API, tablas, columnas, Parquet y variables de entorno. **En español** va lo que leen las personas: docstrings, comentarios, mensajes de error, avisos de la API y documentación.
  ```python
  class EstadoEnfenRespuesta(Salida): ...  # ✗


  class EnfenStatusResponse(OutputModel):  # ✓
      """Estado ENFEN vigente y de dónde sale."""  # ✓ el docstring sigue en español
  ```
- **Glosario** del dominio (usar siempre la misma palabra):

  | Español | Código |
  | --- | --- |
  | cronograma, cuota, plazo, monto, TEA | `schedule`, `installment`, `term_months`, `amount`, `annual_rate` |
  | cronograma fijo / estacional / plan B | `fixed`, `seasonal`, `seasonal_plan_b` |
  | giro, zona, rubro proveedor | `business_type`, `zone`, `supplier_business_type` |
  | mes de la evaluación | `evaluation_month` |
  | contagio | `supplier_contagion` |
  | temporada de la zona | `zone_season` |
  | meses fuertes / flojos / sin ingreso | `strong_months`, `weak_months`, `no_income_months` |
  | excedente, caída, golpe, estacionalidad | `surplus`, `drop`, `shock`, `seasonality` |
  | escenario: normal, lluvias fuertes, Niño fuerte, Niño extraordinario | `scenario`: `normal`, `heavy_rains`, `strong_nino`, `extreme_nino` |
  | estado ENFEN: no activo, vigilancia, alerta | `enfen_status`: `inactive`, `watch`, `alert` |
  | período de gracia total / parcial | `grace_period`: `full`, `partial` |
  | alerta temprana (baja, media, alta) | `early_warning` (`low`, `medium`, `high`) |
  | P(atraso), VP para la Caja, costo total | `p_late`, `lender_pv`, `client_total_cost` |
  | presión de pago | `payment_pressure` |
  | cartera, planificación, exposición, perfil | `portfolio`, `planning`, `exposure`, `profile` |
  | solicitud, contexto de datos, parámetros, resultado | `LoanRequest`, `DataContext`, `Parameters`, `ScheduleResult` |
  | saldo neto, cuotas de otros créditos, saldo de capital | `net_surplus`, `other_debt_payments`, `outstanding_principal` |
  | reprogramación, refinanciamiento, sobreendeudamiento | `reschedule`, `refinance`, `over_indebtedness` |
  | plan B sin ofrecer / ofrecido / aceptado / rechazado / confirmado | `not_offered`, `offered`, `accepted`, `rejected`, `confirmed` |
  | solicitud de reprogramación (solicitada), capacidad de pago, contrato nuevo, central de riesgos revisada | `restructuring_request` (`requested`), `repayment_capacity`, `contract`, `overindebtedness_checked` |
  | impacto confirmado por lluvia (temporada en curso, informativo) | `rain_confirmation`, `confirmed`, `cumulative_ratio` |
  | tiempo de recuperación | `recovery_time_months` |
  | centrales de riesgo, calificación SBS (normal, CPP, deficiente, dudoso, pérdida), deudas vencidas | `credit_bureau`, `sbs_rating` (`normal`, `cpp`, `deficient`, `doubtful`, `loss`), `has_overdue_debts` |
  | préstamo que pidió el cliente (lo copia el asistente de la conversación), primera cuota pedida | `loan_request` (`RequestedLoanModel`), `first_payment_month` |
  | eventos esperados (evaluación cualitativa), ajuste del ingreso | `expected_events`, `income_change_percent`, `income_adjustments` |
  | semáforo (verde, ámbar, rojo), otorgar / con cuidado / derivar a comité | `light` (`green`, `amber`, `red`), `decision` (`grant`, `grant_with_care`, `refer_to_committee`) |
  | historial de evaluaciones, cronograma recomendado, región del gerente regional | `evaluations` (`GET /evaluations`), `recommended_kind`, `region` |
  | campaña comercial, meta de colocación, cobranza prioritaria, probabilidad de que la cuota no alcance | `campaign`, `lending_target`, `collection`, `p_shortfall` |
  | umbrales de negocio (supuestos configurables) | `policy` (`BusinessPolicy`, variables `POLICY_*`) |
  | esquema Pydantic de entrada / salida | `…Request` / `…Response`, o `…Model` si es una pieza (`ScheduleModel`) |

  Palabra nueva: se agrega aquí en el mismo commit. Los ámbitos de los commits (`motor`, `datos`, `agente`) siguen en español: son vocabulario del equipo, no código.
- **Nombres:** `snake_case` para funciones, variables y módulos; `PascalCase` para clases; `MAYUSCULAS` para constantes; `_privada` para lo que no se usa fuera del módulo.
- **Tipos en todo:** parámetros y retornos anotados (ruff `ANN`, pyright). Sin `Any` salvo en el borde con librerías sin tipos. Arreglos de NumPy como `np.ndarray`.
- **Sintaxis moderna:** `list[int]`, `X | None`, `collections.abc.Sequence` (ruff `UP` lo corrige solo).
- **Dataclasses en `domain/`** (`@dataclass(frozen=True)`), **Pydantic en `schemas/`**. No se mezclan.
- **Imports absolutos** desde `app`: `from app.domain.contract import LoanRequest`; en tests, `from tests.conftest import …`.
- **Docstrings** 👁: todo módulo empieza con uno que dice para qué sirve. Funciones públicas, con **una línea** que diga qué hacen; se agregan detalles solo si no son obvios (unidades, convenciones, supuestos).
  ```python
  def fixed_installment(amount: float, annual_rate: float, term_months: int) -> float:
      """Cuota constante por el método francés."""
  ```
- **Funciones cortas y con un solo propósito** 👁. Mejor varias funciones con nombre claro que un comentario largo. Los comentarios explican el **porqué**, no el qué.
- **Sin código comentado** (ruff `ERA`): para eso está git.

## 5. Reglas del dominio

- **Dinero:** `float` en soles dentro del motor; se **redondea a 2 decimales solo al responder** (`schemas/`) o al armar el cronograma final.
- **Meses:** `"YYYY-MM"` en la API y en los cronogramas; meses del año como enteros `1..12`.
- **Tasas:** en decimales (`0.35` = 35 %), nunca en porcentaje. Las cuotas se pagan al final de cada mes.
- **Aleatoriedad:** siempre `np.random.default_rng(p.seed)` (ruff `NPY002` prohíbe `np.random.seed` y compañía).
- **Vectorizar con NumPy** 👁: nada de bucles de Python por trayectoria o por mes en la simulación.
- **Entradas inválidas → `ValueError`** con un mensaje que diga qué está mal (`"Giro sin datos en el contexto: 'x'"`). Si la API necesita distinguir un caso (por ejemplo, sin solución), se crea una excepción propia en `domain/`.
- **Garantías que siempre tienen test:** `VP ≥ VP fijo`; `c_t ≥ c_min` fuera del período de gracia; el plan B solo se activa con disparador y solo en zonas de alto riesgo.
- **El LLM nunca decide la cuota** (ruff bloquea `anthropic` en `domain/`).
- **Privacidad** 👁: el motor y el agente nunca reciben nombres, DNI ni RUC. SUNAT solo agregado por zona y rubro.

## 6. Configuración, secretos y logs

- **Variables de entorno solo a través de `app/config.py`** (ruff `TID251` bloquea `os.environ` y `os.getenv` en el resto).
- Los valores vienen de `.env`, generado desde `.env.equipo` con dotenvx ([docs/entorno.md](../docs/entorno.md)). Variable nueva = se agrega a `.env.equipo` **y** a `Settings`.
- **Logs con `logging`**, nunca `print` (ruff `T20`; los scripts de ETL sí pueden imprimir progreso):
  ```python
  logger = logging.getLogger(__name__)
  logger.info("Contexto: %d giros, %d zonas", len(business_types), len(zones))  # ✓ %d, no f-string
  ```
- Nunca registrar secretos, la cadena de conexión ni datos personales.

## 7. Base de datos

- **SQL explícito con psycopg, sin ORM.** Siempre con parámetros; **nunca** f-strings ni concatenación con valores (ruff `S608`):
  ```python
  cur.execute(f"select * from zonas where id = '{zone}'")  # ✗ inyección SQL
  cur.execute("select * from zonas where id = %s", (zone,))  # ✓
  ```
- SQL en minúsculas, como en `supabase/migrations/`. Consultas largas en un string con triple comilla.
- El esquema solo cambia con una migración en `supabase/migrations/` ([database/README.md](../database/README.md)).
- **La API funciona sin Supabase:** si no responde, se usa `data/fallback/` (`OFFLINE_MODE`). Guardar una evaluación nunca bloquea la respuesta.
- DuckDB siempre en `read_only=True` desde la API.

## 8. API

- Base `/api/v1`. Rutas en inglés, en plural cuando son colecciones y en `kebab-case` si llevan varias palabras (`/catalogs/business-types`, `/planning/zones`).
- Parámetros con `Annotated[...]` (ruff `FAST002`) y `response_model` implícito por el tipo de retorno.
- Cada router con su `tags`. El OpenAPI (`/docs`) es el contrato con el frontend: **cualquier cambio en `schemas/` se avisa al equipo de frontend antes del commit** 👁.
- Mientras un endpoint no tenga la lógica real, devuelve un **mock con la forma exacta** del contrato.
- `HTTPException` solo en `api/`: traduce `ValueError` del motor a `422` y errores inesperados a `500` sin filtrar detalles internos.

## 9. Tests

- `pytest`, en `tests/` como espejo de `app/`.
- **El nombre dice el comportamiento:** `test_plan_b_not_activated_without_trigger`, no `test_plan_b_1`.
- El `DataContext` sintético vive en `tests/conftest.py` y lo usan todos. Las fixtures no necesitan anotaciones de tipo.
- Casos parecidos con `@pytest.mark.parametrize`, no copiando el test.
- **Sin internet, Supabase ni LLM** en los tests: fixtures o mocks. Los tests de la API usan `Settings` sin `.env` (`tests/api/conftest.py`).
- **El SQL de `db/` se prueba contra un Postgres desechable** con las migraciones aplicadas (`tests/db/`). Sin `--db-url` se saltan; CI los corre siempre:
  ```bash
  docker run -d --rm --name pgtest -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17
  for f in tests/db/supabase_stub.sql ../supabase/migrations/*.sql; do docker exec -i pgtest psql -U postgres -q -v ON_ERROR_STOP=1 < "$f"; done
  uv run pytest --db-url "host=127.0.0.1 port=55432 user=postgres password=test dbname=postgres"
  ```
  Nunca contra Supabase: los tests vacían tablas (la fixture se niega).
- Tests de más de unos segundos con `@pytest.mark.lento`.

## 10. Datos y ETL

- Un script por fuente en `scripts/`, que se puede volver a ejecutar sin romper nada.
- Salida en `data/processed/<name>.parquet` en `snake_case`; después se reconstruye el catálogo DuckDB.
- `data/raw/`, los `.parquet` y los `.duckdb` **no se versionan**.

## 11. Dueños

Cada carpeta tiene un dueño ([docs/backend/README.md](../docs/backend/README.md)): `domain/` es de Matías, el resto de `app/`, `scripts/` y `data/` es de Jeffry, y `domain/contract.py` es compartido. Si hace falta tocar la del otro, se avisa primero 👁.
