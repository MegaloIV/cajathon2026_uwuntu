# Contrato del stack tecnológico del backend

**Desafío NEG-01 · Equipo UWUNTU · Cajathon Caja Trujillo 2026**

Este documento fija **qué tecnologías usa el backend, en qué versión y con qué reglas**. Si algo no está aquí, no se agrega sin avisar al equipo: cada dependencia nueva hay que declararla en la tabla de tecnología preexistente (sección 8.3 de las bases).

Complementa al [`README.md`](README.md) (cómo se trabaja el backend y contrato de la API) y a la [propuesta](Propuesta_NEG-01_UWUNTU.md) (qué se construye).

---

## 1. Alcance y decisiones

| | Decisión |
| --- | --- |
| **Nuestro alcance** | Solo el **backend**: API, cálculo (escenarios, simulación, optimizador, plan B), agente LLM, datos y base de datos |
| **Frontend** | **React**, a cargo de otro equipo. Consume nuestra API REST; no compartimos código con él |
| **Lenguaje del backend** | **Python**. El núcleo es cálculo numérico y datos geográficos, y ese ecosistema solo es maduro en Python |
| **Base de datos principal** | **Supabase** (PostgreSQL gestionado) |
| **Conexión a Supabase** | Supabase **desplegado en la nube**, con la cadena **Session pooler** del botón **Connect**. Configuración en [`database/`](database/README.md) |
| **Otras bases de datos** | **Parquet + DuckDB** para los datos públicos pesados de solo lectura. Se configura en [`database/`](database/README.md) |
| **Despliegue** | **Docker Compose** en un VPS |

## 2. Arquitectura

```text
                        ┌──────────────────────── backend/ (FastAPI, Python) ────────────────────────┐
 React (otro equipo)    │                                                                             │
 ──── HTTP + JSON ────▶ │ app/api/  ──▶  domain/  (NumPy, SciPy: escenarios, simulación, optimizador) │
   contrato OpenAPI     │     │           agent/ (LLM por API: perfil y explicación)                 │
   /api/v1/...          │     ▼                                                                       │
                        │  app/db/  ──▶  Supabase (PostgreSQL): catálogos, cartera, estado ENFEN,     │
                        │                evaluaciones                                                  │
                        │  memoria  ◀──  data/processed/ (Parquet): SUNAT, BCRP, PISCO, CENEPRED       │
                        └─────────────────────────────────────────────────────────────────────────────┘
```

- **El contrato con el frontend es el OpenAPI que genera FastAPI** (`/openapi.json`, documentación en `/docs`). El equipo de React puede generar sus tipos con `openapi-typescript`.
- Mientras un endpoint no esté listo, devuelve un **mock con la misma forma**: el frontend nunca espera al backend.

---

## 3. Versiones

### Python

| | Versión |
| --- | --- |
| Python | **3.13** (fijado en `.python-version`; uv lo descarga solo) |
| Rango aceptado | `>=3.12,<3.15` (PyMC no soporta 3.15 todavía) |

### Dependencias (`backend/pyproject.toml`)

Versiones mínimas, verificadas en PyPI el 03/12/2026. `uv.lock` fija la versión exacta.

| Paquete | Versión | Para qué | Fase | Licencia |
| --- | --- | --- | --- | --- |
| `fastapi` | `>=0.165` | API REST y contrato OpenAPI | 0 | MIT |
| `uvicorn[standard]` | `>=0.55` | Servidor de la API | 0 | BSD-3 |
| `pydantic` | `>=2.14` | Esquemas de entrada/salida (contrato con el frontend) | 0 | MIT |
| `pydantic-settings` | `>=2.16` | Configuración desde `.env` | 0 | MIT |
| `psycopg[binary]` | `>=3.3` | Conexión a Supabase (PostgreSQL) | 0 | LGPL-3.0 |
| `psycopg-pool` | `>=3.3` | Pool de conexiones a Supabase | 0 | LGPL-3.0 |
| `numpy` | `>=2.5` | Simulación Monte Carlo vectorizada | 1 | BSD-3 |
| `scipy` | `>=1.18` | Optimizador (`linprog` con HiGHS), cuantiles y distribuciones | 1 | BSD-3 |
| `pandas` | `>=3.1` | Tablas de datos | 1 | BSD-3 |
| `pyarrow` | `>=26.0` | Leer y escribir Parquet | 1 | Apache 2.0 |
| `duckdb` | `>=2.0` | Consultas SQL sobre los Parquet | 1 | MIT |
| `anthropic` | `>=2.16` | Agente conversacional (SDK de Python) | 2 | Apache 2.0 (el servicio es de pago) |

**Grupo `etl`** (solo para los scripts de `scripts/`; la API no los carga):

| Paquete | Versión | Para qué | Licencia |
| --- | --- | --- | --- |
| `xarray` | `>=2026.12` | Leer la lluvia SENAMHI PISCO (NetCDF) | Apache 2.0 |
| `netcdf4` | `>=1.7` | Formato NetCDF para xarray | MIT |
| `geopandas` | `>=1.2` | Cruzar capas CENEPRED con zonas y empresas; generar el GeoJSON de exposición | BSD-3 |
| `shapely` | `>=2.2` | Geometrías para geopandas | BSD-3 |
| `pyogrio` | `>=0.13` | Leer shapefiles y GeoJSON | MIT |
| `pdfplumber` | `>=0.11` | Extraer tablas de los PDF (ENFEN, BCRP) | MIT |

**Grupo `bayes`** (Fase 3, opcional):

| Paquete | Versión | Para qué | Licencia |
| --- | --- | --- | --- |
| `pymc` | `>=6.4` | Modelo jerárquico bayesiano del flujo, **solo fuera de línea** (ver regla 6.3) | Apache 2.0 |

**Grupo `dev`:**

| Herramienta | Versión | Para qué |
| --- | --- | --- |
| `uv` | `>=0.13` | Entornos, dependencias y `uv.lock` (se instala en el sistema, no en el proyecto) |
| `ruff` | `>=0.17` | Lint y formato |
| `pyright` | `>=1.1.414` | Verificación de tipos |
| `pytest` | `>=9.2` | Tests |
| `httpx` | `>=0.29` | Cliente de pruebas de FastAPI (`TestClient`) |
| Supabase CLI | última (`npx supabase`) | Migraciones del esquema y base local para desarrollo |

---

## 4. Lo que **no** usamos

| No usamos | Por qué |
| --- | --- |
| Streamlit | El frontend es React, a cargo de otro equipo. |
| SDK `supabase` de Python | Sus ventajas son Auth, Storage y Realtime desde el cliente. El backend solo necesita SQL, y psycopg le da acceso directo a PostgreSQL, transacciones y lectura con pandas. |
| ORM (SQLAlchemy, etc.) | Pocas tablas y consultas simples: SQL directo en `app/db/` es más rápido de escribir y de leer. |
| CVXPY, OR-Tools | El problema es lineal: SciPy `linprog` lo resuelve en milisegundos sin dependencias extra. Quedan en la tabla 8.3 como alternativa declarada. |
| Redis, Celery, colas | Ningún cálculo tarda lo bastante para necesitarlas. |
| LangChain u otros frameworks de agentes | Son dos llamadas al LLM con salida estructurada. El SDK directo basta. |
| pip, venv, requirements.txt | Reemplazados por uv y `uv.lock`. |

---

## 5. Bases de datos

### 5.1 Qué va en cada una

| Dato | Dónde | Por qué |
| --- | --- | --- |
| Catálogos de giros y zonas | **Supabase** | Los consulta el frontend y los puede editar el equipo |
| Cartera sintética de la Caja (clientes, giro, zona, historial) | **Supabase** | Datos tabulares que se consultan y se cruzan |
| Estado ENFEN vigente (y su historial de cambios) | **Supabase** | `PUT /enfen/status` lo cambia en la demo y debe persistir |
| Evaluaciones: entrada del analista + 3 cronogramas generados | **Supabase** | Historial de lo calculado; permite mostrar evaluaciones anteriores |
| Padrón SUNAT, series BCRP, MIDAGRI, PISCO, capas CENEPRED | **Parquet** en `data/processed/` | Datos públicos pesados, de solo lectura, procesados antes de la demo |
| Perfiles de temporada y exposición por zona ya calculados | **Parquet** (y copia en Supabase si el frontend los necesita) | El cálculo los lee en memoria |

### 5.2 Reglas de Supabase
- **Conexión:** psycopg con la cadena **Session pooler** del botón **Connect** (puerto 5432, IPv4, con `?sslmode=require`) en `DATABASE_URL`. No usar *Direct connection* (solo IPv6, no funciona desde la red de Docker) ni *Transaction pooler* (sin prepared statements). Detalle en [`database/README.md`](database/README.md).
- **Pool pequeño** (`DB_POOL_MAX=5`): el Session pooler limita las conexiones por proyecto.
- **Secretos:** la contraseña y `DATABASE_URL` **solo en el `.env` del servidor**, nunca en el frontend ni en el repositorio.
- **Esquema versionado:** cada cambio es un archivo SQL en `supabase/migrations/`, creado con `npx supabase migration new <nombre>` y aplicado con `npx supabase db push`. Nadie cambia tablas a mano desde el dashboard.
- **Acceso:** el frontend **no** consulta Supabase directamente; todo pasa por la API. Así el contrato es uno solo.
- **Mapas:** el GeoJSON de exposición se genera con geopandas en `scripts/`. PostGIS (disponible en Supabase) solo se activa si hace falta hacer consultas geográficas en vivo.

### 5.3 La demo no depende de internet
Supabase está en la nube. Si el hub se queda sin conexión, **`POST /schedules` debe seguir funcionando**:
- Catálogos, estado ENFEN y perfiles se cargan **al arrancar** y se guardan en memoria.
- Si Supabase no responde al arrancar, se usan las copias de `data/fallback/` (`OFFLINE_MODE=true`).
- Guardar una evaluación en Supabase **no bloquea** la respuesta: si falla, se registra en el log y se devuelven igual los cronogramas.

### 5.4 Parquet + DuckDB
- Los scripts de `scripts/` (grupo `etl`) descargan, limpian y escriben Parquet en `data/processed/`.
- [`database/duckdb/build_catalog.py`](database/duckdb/build_catalog.py) crea el catálogo `data/duckdb/uwuntu.duckdb`: una vista por Parquet más las vistas SQL de `database/duckdb/views/`.
- La API abre el catálogo **en solo lectura** al arrancar (lifespan de FastAPI). Solo el constructor del catálogo escribe.
- Los Parquet pesados no se versionan; se regeneran con los scripts.

### 5.5 Agregar otra base de datos
Solo si aparece un caso que Supabase y DuckDB no cubren. Antes, revisar las extensiones que ya trae Supabase (por ejemplo, `pgvector` para búsqueda vectorial o PostGIS para consultas geográficas). Si hace falta otra: avisar al equipo y documentarla aquí, en `database/` y en la tabla 8.3.

---

## 6. Reglas por pieza

### 6.1 Simulación (`domain/simulation.py`)
- NumPy vectorizado: ~1000 trayectorias × escenario × mes en un solo arreglo, sin bucles de Python por trayectoria.
- **Semilla fija**: `np.random.default_rng(seed)`, con la semilla en la configuración. La demo debe dar los mismos números cada vez que se corre.

### 6.2 Optimizador (`domain/optimizer.py`)
- **El cronograma base (estacional) se optimiza en el escenario normal**: temporada del giro, ciclo productivo e ingresos del hogar. El Niño solo entra en el plan B ([entrevista con el mentor](docs/entrevista-mentor.md)).
- **`scipy.optimize.linprog(method="highs")`**. Es un programa lineal:

  | Regla | Restricción lineal |
  | --- | --- |
  | La Caja no pierde valor | `VP(c) ≥ VP(cuota fija)` |
  | Cuota pagable | `c_t ≤ cuantil_ε(excedente_t)` en el escenario normal, con el cuantil calculado de la simulación |
  | Cuota ≤ % del excedente | `c_t ≤ α · E[excedente_t]`, con α entre 0.30 y 0.40 del saldo neto ([experto](docs/entrevista-experto-financiero.md)) |
  | Cuota acorde a la capacidad | `c_t ≥ β · E[excedente_t]` en meses con ingreso |
  | Hábito de pago | `c_t ≥ c_min`, salvo en el período de gracia |
  | Período de gracia | total: `c_t = 0`; parcial: `c_t = intereses del mes` (restricciones de igualdad, siguen siendo lineales) |
  | Costo acotado | `Σ c_t ≤ (1 + tope) · Σ fixed_installment` |

- **Objetivo: maximizar la holgura mínima** (excedente en el peor cuantil menos la cuota). Minimizar P(atraso) directamente exige variables enteras y es más lento.
- **La P(atraso) de cada escenario se calcula después** con las trayectorias simuladas, para mostrarla.
- Si el problema no tiene solución: se relaja ε, se reintenta y se informa al analista en la respuesta.
- Tests obligatorios: siempre `VP ≥ VP fijo`, y `c_t ≥ c_min` fuera del período de gracia.

### 6.3 Pronóstico del flujo (`domain/cash_flow.py`)
- **Fases 1 y 2:** perfil de temporada por giro (BCRP, MIDAGRI) combinado con el perfil del cliente mediante un **promedio ponderado en NumPy**: con poca información del cliente pesa más el giro; con más información, el cliente.
- **Fase 3 (si sobra tiempo):** PyMC, pero **nunca dentro de una petición**, porque el muestreo tarda minutos. Se ajusta con un script, se guardan los parámetros en `data/processed/` y la API solo los lee.

### 6.4 Agente LLM (`agent/`)
- SDK `anthropic`, modelo **`claude-sonnet-5-5`** con esfuerzo `low`. Modelo y clave se leen de `.env` (`LLM_MODEL`, `LLM_API_KEY`).
- **Salida estructurada con Pydantic**: `client.messages.parse(..., output_format=ClientProfile)` devuelve el perfil ya validado. No se parsea JSON a mano.
- **Timeout de unos 15 s.** Si falla o no hay internet: el frontend muestra el formulario manual del perfil y la explicación sale de una plantilla. **La demo no depende del LLM.**
- Antes de enviar la conversación se eliminan nombres y documentos. **El LLM no decide la cuota**: solo extrae el perfil y explica.

### 6.5 API (`app/api/`, `app/schemas/`)
- Base `/api/v1`. Los endpoints solo validan y llaman a `domain/` o `app/db/`.
- `domain/` no importa nada de FastAPI ni de la base de datos: se prueba solo y se puede usar desde un notebook.
- **CORS** habilitado solo para el origen del frontend React (`FRONTEND_ORIGIN` en `.env`).
- Todo cambio en `schemas/` se avisa al equipo de frontend antes del commit.
- `POST /schedules` mide y devuelve `compute_time_ms`. Debe tardar menos de 60 s; el objetivo es menos de 5 s.
- `GET /exposure` devuelve GeoJSON estándar, listo para Leaflet en React.
- `GET /planning/zones` (gerentes regionales) se calcula con la cartera y los datos ya cargados en memoria; no corre la simulación completa en cada petición.

---

## 7. Variables de entorno

Los valores reales están en [`.env.equipo`](.env.equipo), **cifrados con dotenvx** y versionados en el repositorio. Cada integrante genera su `.env` local con un comando: ver [`docs/entorno.md`](docs/entorno.md). Estas son las variables:

```dotenv
# Supabase
DATABASE_URL=            # Connect → Session pooler, con ?sslmode=require (ver database/.env.example)
DB_POOL_MIN=1
DB_POOL_MAX=5
SUPABASE_URL=            # https://<ref>.supabase.co (solo si se usa la API REST/Storage de Supabase)
SUPABASE_SECRET_KEY=     # sb_secret_... cifrada; nunca en el frontend
HOST_DATA_DIR=../backend/data   # datos para Docker Compose, relativo a database/

# LLM
LLM_API_KEY=
LLM_MODEL=claude-sonnet-5-5

# API
FRONTEND_ORIGIN=http://localhost:5173
DATA_DIR=./data           # relativo a backend/: Parquet en processed/, catálogo en duckdb/
OFFLINE_MODE=false       # true → usa data/fallback, sin Supabase ni LLM
SEED=2026                # semilla de la simulación

# Parámetros de la Caja (supuestos hasta que los defina)
LATE_EPSILON=0.10
SURPLUS_ALPHA=0.60      # pasa a 0.40 (30–40 % del saldo neto) cuando Matías lo valide
CAPACITY_BETA=0.30      # cuota mínima como % del excedente en meses con ingreso
ZONE_ALERT_THRESHOLD=0.30  # probabilidad de impacto desde la que una zona activa plan B y alerta temprana
TOTAL_COST_CAP=0.05
```

---

## 8. Cómo levantar el backend

```bash
cd backend
uv sync                              # crea .venv con Python 3.13 y las dependencias
uv sync --group etl                  # solo si vas a correr los scripts de datos
cp .env.example .env                 # completar DATABASE_URL y LLM_API_KEY
npx supabase db push                 # aplicar las migraciones al proyecto de Supabase
uv run python scripts/<fuente>.py    # generar data/processed/ (solo la primera vez)
uv run uvicorn app.main:app --reload # http://localhost:8000/docs

# calidad
uv run ruff check . && uv run ruff format .
uv run pyright
uv run pytest
```

---

## 9. Actualización de la tabla 8.3 (tecnología preexistente)

Hay que **agregar** estos componentes antes de la entrega y **quitar Streamlit**. Los demás ya están declarados en la propuesta.

| Componente | Uso | Titular y licencia |
| --- | --- | --- |
| FastAPI, Uvicorn, Pydantic | API del backend y esquemas | Código abierto (MIT y BSD-3) |
| Supabase | Base de datos PostgreSQL gestionada | Supabase Inc.; plataforma de código abierto (Apache 2.0), servicio en la nube |
| PostgreSQL, psycopg | Motor de base de datos y conexión | Código abierto (licencia PostgreSQL y LGPL-3.0) |
| React | Interfaz del analista (equipo de frontend) | Código abierto (MIT) |
| NumPy | Simulación Monte Carlo | Código abierto (BSD-3) |
| xarray, netCDF4 | Lluvia SENAMHI PISCO | Código abierto (Apache 2.0 y MIT) |
| geopandas, Shapely, pyogrio | Cruce de capas CENEPRED por zona | Código abierto (BSD-3 y MIT) |
| pdfplumber | Lectura de comunicados en PDF | Código abierto (MIT) |
| SDK de Anthropic para Python | Cliente del modelo de lenguaje | Código abierto (Apache 2.0); el servicio es de pago por uso |
| Docker, Docker Compose | Contenedores y despliegue en el VPS | Código abierto (Apache 2.0) |
| uv, Ruff, Pyright, pytest | Herramientas de desarrollo | Código abierto (MIT y Apache 2.0) |
