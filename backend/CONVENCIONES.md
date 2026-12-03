# Convenciones del backend

Reglas para escribir código en `backend/`, para personas y agentes de IA. Las tecnologías y sus versiones están en [STACK.md](../STACK.md); el reparto de tareas, en [docs/backend/](../docs/backend/README.md).

## Comandos

Todo se ejecuta desde `backend/` con **uv**: no se usa `pip` ni se activa el entorno a mano.

```bash
uv sync                                   # instala dependencias (incluye el grupo dev)
uv run uvicorn app.main:app --reload      # API en http://localhost:8000/docs
uv run pytest                             # tests
uv run ruff check . --fix                 # lint
uv run ruff format .                      # formato
uv run pyright                            # tipos
uv add <paquete>                          # dependencia nueva (actualiza pyproject.toml y uv.lock)
uv add --group etl <paquete>              # dependencia solo para los scripts de ETL
uv run --group etl python scripts/<fuente>.py
```

**Antes de cada commit:**
```bash
uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest
```
Todo debe pasar sin errores.

## Estructura y capas

```text
backend/
├── app/
│   ├── main.py        # crea la app FastAPI y monta los routers
│   ├── config.py      # Settings (pydantic-settings): única forma de leer variables de entorno
│   ├── api/           # endpoints: validan con schemas/ y llaman a domain/, db/ o datos/
│   ├── schemas/       # modelos Pydantic: contrato con el frontend (OpenAPI)
│   ├── domain/        # motor de cálculo: funciones puras (tipos.py = contrato motor ↔ API)
│   ├── db/            # Supabase con psycopg: pool y consultas SQL
│   ├── datos/         # carga al arrancar: catálogo DuckDB, Parquet, fallback → ContextoDatos
│   └── agente/        # LLM: perfil y explicación, con respaldo si falla
├── scripts/           # ETL: un script por fuente → data/processed/*.parquet
├── data/              # raw/ (no se versiona), processed/, fallback/, duckdb/ (no se versiona)
└── tests/             # domain/, api/, datos/ (espejo de app/)
```

**Quién puede importar a quién:**

| Capa | Puede importar | Nunca importa |
| --- | --- | --- |
| `domain/` | NumPy, SciPy, la biblioteca estándar y otros módulos de `domain/` | FastAPI, Pydantic, psycopg, DuckDB, `app.config`, el SDK del LLM |
| `api/` | `schemas/`, `domain/`, `db/`, `datos/`, `agente/`, `config` | — |
| `db/`, `datos/`, `agente/` | `domain.tipos`, `config` | `api/` |
| `schemas/` | Pydantic, `domain.tipos` (solo para convertir) | `api/`, `db/` |

- **`domain/` es puro:** recibe todo por parámetro (datos, parámetros, semilla) y devuelve dataclasses de `tipos.py`. Así se prueba solo y se usa desde un notebook.
- **`api/` no tiene lógica de negocio.** Si un endpoint pasa de unas 20 líneas, la lógica va a otra capa.
- **Conversión en el borde:** `api/` convierte el esquema Pydantic → dataclass de `tipos.py` → motor → dataclass → esquema Pydantic.

## Estilo de código

- **Idioma:** nombres del dominio en **español** y sin tildes en el código (`cuota_minima`, `generar_cronogramas`, `PlanB`); términos técnicos estándar en inglés cuando son de la herramienta (`router`, `settings`, `pool`). Docstrings, comentarios y mensajes en español.
- **Nombres:** `snake_case` para funciones, variables y módulos; `PascalCase` para clases; `MAYUSCULAS` para constantes.
- **Tipos en todo:** parámetros y retornos con anotaciones. `pyright` en modo `standard` sin errores. Nada de `Any` salvo en el borde con librerías sin tipos.
- **Sintaxis moderna:** `list[int]`, `X | None`, `match` cuando aclara. Ruff (`UP`) lo corrige solo.
- **Dataclasses en `domain/`** (`@dataclass(frozen=True)`), **Pydantic en `schemas/`**. No se mezclan.
- **Funciones cortas** y con un solo propósito. Mejor varias funciones con nombre claro que un comentario largo.
- **Sin `print`:** usar `logging.getLogger(__name__)`. Nunca registrar secretos, la cadena de conexión ni datos personales.

## Reglas del dominio

- **Dinero:** `float` en soles dentro del motor; se **redondea a 2 decimales solo al responder** en `schemas/`.
- **Meses:** `"YYYY-MM"` en la API y en los cronogramas; meses del año como enteros `1..12`.
- **Tasas:** en decimales (`0.35` = 35 %), nunca en porcentaje.
- **Aleatoriedad:** siempre `np.random.default_rng(seed)` con la semilla de `Parametros`. Nunca `np.random.seed` ni `random`.
- **Vectorizar con NumPy:** nada de bucles de Python por trayectoria o por mes en la simulación.
- **Garantías que siempre tienen test:** `VP ≥ VP fijo`; `c_t ≥ c_min` fuera del período de gracia; el plan B solo se activa con disparador y solo en zonas de alto riesgo.
- **El LLM nunca decide la cuota.** Solo extrae el perfil y explica.
- **Privacidad:** el motor y el agente nunca reciben nombres, DNI ni RUC. SUNAT solo agregado por zona y rubro.

## Configuración y secretos

- **Variables de entorno solo a través de `app/config.py`** (`Settings` de pydantic-settings). Ningún otro módulo lee `os.environ`.
- Los valores vienen de `.env`, generado desde `.env.equipo` con dotenvx ([docs/entorno.md](../docs/entorno.md)). Variable nueva = se agrega a `.env.equipo` **y** a `Settings`.
- Nunca se escriben secretos en el código, los tests ni los logs.

## Base de datos

- **SQL explícito con psycopg, sin ORM.** Siempre con parámetros (`%s`, `%(nombre)s`); **nunca** f-strings ni concatenación con valores.
- El esquema solo cambia con una migración en `supabase/migrations/` ([database/README.md](../database/README.md)).
- **La API funciona sin Supabase:** si no responde, se usa `data/fallback/` (`OFFLINE_MODE`). Guardar una evaluación nunca bloquea la respuesta.
- DuckDB siempre en `read_only=True` desde la API.

## API

- Base `/api/v1`. Rutas en español, en plural y en `kebab-case` si llevan varias palabras (`/catalogos/giros`, `/planificacion/zonas`).
- Cada endpoint declara `response_model` y `tags`. El OpenAPI (`/docs`) es el contrato con el frontend: **cualquier cambio en `schemas/` se avisa al equipo de frontend antes del commit**.
- Mientras un endpoint no tenga la lógica real, devuelve un **mock con la forma exacta** del contrato.
- Errores: `HTTPException` solo en `api/`. `domain/` lanza excepciones propias (por ejemplo, `SinSolucionError`) y `api/` las traduce a 4xx o 5xx.

## Tests

- `pytest`, en `tests/` como espejo de `app/` (`tests/domain/test_optimizador.py`).
- Nombre que diga el comportamiento: `test_plan_b_no_se_activa_sin_disparador`.
- El `ContextoDatos` sintético vive en `tests/conftest.py` y lo usan todos.
- Los tests no usan internet, Supabase ni el LLM: se usan fixtures o mocks.
- Tests lentos con `@pytest.mark.lento` (se excluyen con `uv run pytest -m "not lento"`).

## Datos y ETL

- Un script por fuente en `scripts/`, que se puede volver a ejecutar sin romper nada (idempotente).
- Salida en `data/processed/<nombre>.parquet` en `snake_case`; después se reconstruye el catálogo DuckDB.
- `data/raw/`, los `.parquet` y los `.duckdb` **no se versionan**.

## Git (se trabaja en `main`)

- Commits **pequeños**, en español y en imperativo: `agrega restricción de VP al optimizador`.
- **Antes de hacer push:** `git pull --rebase` y vuelve a pasar los checks.
- No se sube nada de herramientas de IA (`.claude/`, `CLAUDE.md`, `.cursor/`…): ya están en `.gitignore`.
- Respetar los dueños de cada carpeta ([docs/backend/README.md](../docs/backend/README.md)): si hace falta tocar la del otro, avisar primero.
