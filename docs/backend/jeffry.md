# Tareas de Jeffry: plataforma, datos e integración

Dueño de: `backend/app/` (salvo `domain/`), `backend/scripts/`, `backend/data/`, `database/`, `supabase/`, Docker y despliegue. Reparto general y contrato con el motor: [README.md](README.md).

**Tu objetivo:** que el motor de Matías tenga datos reales **para cualquier giro y zona del padrón SUNAT**, que el frontend tenga una API estable desde la primera hora y que todo corra en el VPS.

---

## Bloque 0 · Esqueleto

- [x] **Proyecto `backend/` con uv**: `pyproject.toml` con las dependencias de [STACK.md](../../STACK.md), grupos `dev`, `etl` y `bayes`, `.python-version` (3.13) y `uv.lock`.
  - *Terminado cuando:* `uv sync && uv run pytest` funciona en una máquina limpia.
- [x] **`app/config.py`** con `pydantic-settings`: lee `../.env` y `.env` (las variables de [entorno.md](../entorno.md)).
- [x] **FastAPI con `/health` y todos los endpoints de la sección 4 del README devolviendo mocks** con la forma exacta del contrato (`/api/v1/...`). CORS para `FRONTEND_ORIGIN`.
  - *Terminado cuando:* el equipo de React ve los endpoints en `/docs` y puede consumirlos.
- [x] **`app/schemas/`**: modelos Pydantic de entrada y salida de cada endpoint. Son el contrato con el frontend: cualquier cambio se avisa antes del merge.
- [x] **`app/domain/contract.py`, junto con Matías** (contrato del motor, sección 2 del README).
- [ ] **Docker**: `backend/Dockerfile` (imagen uv, Python 3.13) y `compose.yaml` en la raíz que incluya `database/compose.yaml` y monte `backend/data` en `/data`.
  - *Terminado cuando:* `docker compose up` levanta la API y `/health` responde.
  - *Estado:* archivos listos; CI construye la imagen y prueba `/health` en cada push (job `docker`). Falta probarlo en tu máquina.
- [x] **Compartir la clave de dotenvx con Matías** por un enlace de un solo uso, y guardar un respaldo en tu gestor de contraseñas.

## Bloque 1 · Funcionalidad crítica

- [ ] **Supabase**: ~~cadena *Session pooler* en `.env.equipo`~~ (hecho) y primera migración (`npx supabase migration new create_base`) con las tablas `business_types`, `zones`, `enfen_status` (con historial) y `evaluations`.
- [ ] **`app/db/`**: pool de psycopg (`DB_POOL_MAX`) en el lifespan de FastAPI y funciones SQL para leer catálogos y leer/cambiar el estado ENFEN.
- [ ] **ETL `scripts/sunat_registry.py`** (padrón reducido RUC ya descargado): empresas activas por **distrito × rubro** (rubro estimado por palabras del nombre, como en el apartado 3 de la propuesta) → `data/processed/sunat_companies.parquet`. **Solo agregados**: el Parquet no guarda RUC ni razón social.
- [ ] **Catálogos desde SUNAT**: los **giros** son los rubros detectados y las **zonas**, los distritos. Cada giro se asigna a un **sector BCRP** (agro, manufactura, comercio, servicios/turismo, etc.) en una tabla `business_type_sector`. Carga en Supabase, copia en `data/fallback/` y endpoints `GET /catalogs/business-types` y `/catalogs/zones` reales.
- [ ] **ETL `scripts/bcrp_sectors.py`**: series mensuales de La Libertad por sector → `data/processed/business_seasonality.parquet` (giro, 12 factores con promedio 1.0). Un giro sin serie propia usa la de su sector.
  - *Terminado cuando:* **todos** los giros del catálogo tienen estacionalidad, con un test que lo comprueba, y el catálogo DuckDB lo expone.
- [ ] **Tablas base de escenarios** (`base_probabilities` del ICEN y `enfen_adjustment` por estado) → Parquet. Si el ICEN no está a tiempo: una tabla fija documentada como supuesto.
- [ ] **`app/datasets/context.py`**: arma el `DataContext` real al arrancar, desde DuckDB y Supabase, con fallback a `data/fallback/` si Supabase no responde (`OFFLINE_MODE`).
  - *Terminado cuando:* un test recorre todos los giros y zonas del catálogo y ninguno falta en el contexto (exposición por defecto documentada para zonas sin capa CENEPRED).
- [x] **Conectar `POST /schedules`** a `generate_schedules` de Matías: convertir el esquema Pydantic a `LoanRequest`, y `ScheduleResult` a la respuesta. Medir y devolver `compute_time_ms`. *(Hoy con el `DataContext` de demostración; pasa a datos reales con `context.py`.)*
- [ ] **`GET` y `PUT /enfen/status`** reales: el `PUT` guarda en Supabase, actualiza el estado en memoria y el siguiente `POST /schedules` ya lo usa. `GET /scenarios` llama a `scenario_probabilities`. *(Hecho todo salvo guardar en Supabase: hoy el estado vive solo en memoria.)*
- [x] **Tests de la API** (`tests/api/`) con `TestClient`: forma de las respuestas y que el cambio de ENFEN cambie las probabilidades.

**✅ Integración 1 (con Matías):** `POST /schedules` real de punta a punta en menos de 5 s.

## Bloque 2 · Demo completa

- [ ] **Agente LLM** (`app/agent/`):
  - `profile.py`: conversación → `ClientProfile` (incluye **meses sin ingreso** del ciclo productivo y **otros ingresos del hogar**) con `client.messages.parse(..., output_format=...)`, `claude-opus-5-5`, esfuerzo `low` y timeout de unos 15 s. Antes de enviar, quitar nombres y documentos (DNI, RUC).
  - `explanation.py`: cronograma → explicación en lenguaje simple.
  - Respaldo si falla: error claro para que el frontend muestre el formulario manual, y explicación por plantilla.
  - Endpoints `POST /profile` y `POST /schedules/explanation`.
- [ ] **Exposición** 🔁: ETL `scripts/cenepred.py` (susceptibilidad a inundación y huaico por zona), cruce con `sunat_companies` usando geopandas → `data/processed/zone_exposure.parquet` y GeoJSON. `GET /exposure` real, para todas las zonas del catálogo.
- [ ] **Riesgo por zona × mes** (`zone_monthly_risk` del contexto): exposición de la zona × temporada de lluvias (noviembre a abril en el norte) × probabilidad de escenario → `data/processed/zone_monthly_risk.parquet`.
- [ ] **`GET /planning/zones`** para gerentes regionales: llama a `plan_zones` de Matías (mock mientras tanto), con filtro por región o agencia.
- [x] **`early_warning` y `grace_period`** en los esquemas de `POST /schedules` y aviso al equipo de React del cambio de nombres (`seasonal`, `seasonal_plan_b`).
- [ ] **Cartera sintética**: cargar los datos de la Caja (o generarlos con las fuentes públicas si no traen giro y zona; incluir clientes **sin RUC**) en Supabase. Función `load_portfolio()` para el backtest de Matías y `POST /portfolio/simulation` conectado.
- [ ] **Guardar cada evaluación** en Supabase **sin bloquear** la respuesta: si falla, se registra en el log y se responde igual.
- [ ] **Estado ENFEN de respaldo** en `data/fallback/` (último comunicado) y respuestas de ejemplo para `OFFLINE_MODE=true`.
- [ ] **Despliegue en el VPS**: Docker y Compose instalados, `.env` descifrado con la clave como variable de entorno, catálogo DuckDB construido, API detrás de HTTPS (Caddy o el proxy que tenga el VPS) y URL entregada al equipo de React.
  - *Terminado cuando:* el frontend desplegado consume la API del VPS.

**✅ Integración 2 (con Matías y el equipo de React):** ensayo completo de los 4 puntos de la demo contra el VPS.

## Bloque 3 · Si sobra tiempo

- [ ] ETL `scripts/pisco_rainfall.py` (NetCDF con xarray): lluvia por zona en 1998, 2017 y 2023, para combinar con el disparador del plan B.
- [ ] Datos de contagio: giro → giro proveedor y su exposición (SUNAT).

---

## Lo que necesitas de Matías
| Qué | Cuándo | Mientras tanto |
| --- | --- | --- |
| `generate_schedules` y `scenario_probabilities` | Bloque 1 | `ScheduleResult` de prueba con la forma del contrato |
| Backtest de cartera (`domain/portfolio.py`) | Bloque 2 | Mock de `/portfolio/simulation` |
| `plan_zones` | Bloque 2 | Mock de `/planning/zones` |

## Lo que Matías necesita de ti
| Qué | Cuándo | Mientras tanto, él usa |
| --- | --- | --- |
| `contract.py` acordado | Bloque 0 | — (se hace juntos) |
| Estacionalidad por giro, `base_probabilities`, `enfen_adjustment` reales | Bloque 1 | Fixture `DataContext` sintético |
| `zone_monthly_risk` real | Bloque 2 | Fixture con riesgo alto de noviembre a abril |
| Cartera sintética cargada | Bloque 2 | Cartera sintética generada en el test |
