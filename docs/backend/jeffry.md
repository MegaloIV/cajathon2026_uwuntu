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
- [x] **Docker**: `backend/Dockerfile` (imagen uv, Python 3.13) y `compose.yaml` en la raíz que incluya `database/compose.yaml` y monte `backend/data` en `/data`.
  - *Terminado cuando:* `docker compose up` levanta la API y `/health` responde.
- [x] **Compartir la clave de dotenvx con Matías** por un enlace de un solo uso, y guardar un respaldo en tu gestor de contraseñas.

## Bloque 1 · Funcionalidad crítica

- [x] **Supabase**: cadena *Session pooler* en `.env.equipo` y primera migración (`20261203000003_create_base.sql`, aplicada) con las tablas `business_types`, `zones`, `enfen_status` (con historial) y `evaluations`.
- [x] **`app/db/`**: pool de psycopg (`DB_POOL_MAX`) en el lifespan de FastAPI y funciones SQL para leer catálogos y leer/cambiar el estado ENFEN. *(Pool, estado ENFEN, catálogos (`app/db/catalogs.py`) y evaluaciones.)*
- [x] **ETL `scripts/sunat_registry.py`** (padrón reducido RUC del 03/12/2026 en `data/raw/`; cómo descargarlo: `backend/scripts/README.md`): empresas activas por **distrito × rubro** (rubro estimado por palabras del nombre, como en el apartado 3 de la propuesta) → `data/processed/sunat_companies.parquet`. **Solo agregados**: el Parquet no guarda RUC ni razón social. *(84 distritos de La Libertad, 27 giros, 43 107 RUC 20 activos; detalle en [fuentes-datos-etl.md §2.9](fuentes-datos-etl.md).)*
- [x] **Catálogos desde SUNAT**: los **giros** son los rubros detectados y las **zonas**, los distritos. Cada giro se asigna a un **sector BCRP** (agro, manufactura, comercio, servicios/turismo, etc.) en una tabla `business_type_sector`. Carga en Supabase, copia en `data/fallback/` y endpoints `GET /catalogs/business-types` y `/catalogs/zones` reales. *(Sector BCRP como columna `bcrp_sector` de `business_types`; carga con `scripts/load_catalogs.py`; cargado en Supabase el 03/12/2026: 84 zonas, 27 giros y 888 conteos.)*
- [x] **ETL `scripts/bcrp_sectors.py`**: series mensuales de La Libertad por sector → `data/processed/business_seasonality.parquet` (giro, 12 factores con promedio 1.0). Un giro sin serie propia usa la de su sector. *(Hecho por sector: `sector_seasonality.parquet`, 15 sectores. El paso giro → sector va con el catálogo SUNAT, en `business_types.bcrp_sector`. Detalle en `fuentes-datos-etl.md` §2.1.)*
  - *Terminado cuando:* **todos** los giros del catálogo tienen estacionalidad, con un test que lo comprueba, y el catálogo DuckDB lo expone.
- [x] **Tablas base de escenarios** (`base_probabilities` del ICEN y `enfen_adjustment` por estado) → Parquet. Si el ICEN no está a tiempo: una tabla fija documentada como supuesto. *(`base_probabilities` con `scripts/icen.py`; `enfen_adjustment` con `scripts/enfen_bulletins.py`, y `shock` con `scripts/shock_analogs.py`.)*
- [x] **`app/datasets/context.py`**: arma el `DataContext` real al arrancar, desde DuckDB y Supabase, con fallback a `data/fallback/` si Supabase no responde (`OFFLINE_MODE`). *(Lee los Parquet de `data/processed/`, luego la copia de `data/fallback/` y, si falta, un supuesto avisado en `notices`; sin catálogo SUNAT usa el de demostración. Conectado en `main.py`, `/catalogs`, `/exposure` y `/profile`.)*
  - *Terminado cuando:* un test recorre todos los giros y zonas del catálogo y ninguno falta en el contexto (exposición por defecto documentada para zonas sin capa CENEPRED).
- [x] **Conectar `POST /schedules`** a `generate_schedules` de Matías: convertir el esquema Pydantic a `LoanRequest`, y `ScheduleResult` a la respuesta. Medir y devolver `compute_time_ms`. *(Hoy con el `DataContext` de demostración; pasa a datos reales con `context.py`.)*
- [x] **`GET` y `PUT /enfen/status`** reales: el `PUT` guarda en Supabase, actualiza el estado en memoria y el siguiente `POST /schedules` ya lo usa. `GET /scenarios` llama a `scenario_probabilities`. *(Al arrancar se carga el último de Supabase; si no responde, el de respaldo con aviso.)*
- [x] **Tests de la API** (`tests/api/`) con `TestClient`: forma de las respuestas y que el cambio de ENFEN cambie las probabilidades.

- [ ] **Del experto financiero** ([entrevista](../entrevista-experto-financiero.md)): `other_debt_payments` en los esquemas de `/profile` y `/schedules` y en el prompt del agente (créditos en otras entidades y cuánto paga al mes); avisar al frontend. *(Hecho en los esquemas; falta el prompt del agente.)* Cuando Matías valide, `SURPLUS_ALPHA=0.40` en `.env.equipo` y `config.py`.

**✅ Integración 1 (con Matías):** `POST /schedules` real de punta a punta en menos de 5 s.

## Bloque 2 · Demo completa

- [x] **Agente LLM** (`app/agent/`): *(anonimización, cliente en el lifespan, perfil con salida estructurada y explicación con la plantilla de respaldo; tests con el SDK simulado. Falta: probar con la clave real cuando exista `LLM_API_KEY`.)*
  - `profile.py`: conversación → `ClientProfile` (incluye **meses sin ingreso** del ciclo productivo y **otros ingresos del hogar**) con `client.messages.parse(..., output_format=...)`, `claude-opus-5-5`, esfuerzo `low` y timeout de unos 15 s. Antes de enviar, quitar nombres y documentos (DNI, RUC).
  - `explanation.py`: cronograma → explicación en lenguaje simple.
  - Respaldo si falla: error claro para que el frontend muestre el formulario manual, y explicación por plantilla.
  - Endpoints `POST /profile` y `POST /schedules/explanation`.
- [x] **Exposición** 🔁: ETL `scripts/cenepred.py` (susceptibilidad a inundación y huaico por zona), cruce con `sunat_companies` usando geopandas → `data/processed/zone_exposure.parquet` y GeoJSON. `GET /exposure` real, para todas las zonas del catálogo. *(Escenario de riesgo FEN de CENEPRED/SIGRID (26/06/2026) cruzado con 25 877 negocios de Overture con DuckDB spatial: exposición = puntaje medio de los negocios, encogido hacia la referencia por viviendas de CENEPRED; el área no pesa. 84 zonas: 39 altas, 36 medias, 9 bajas; Trujillo 1.00, El Porvenir 0.99. `load_catalogs` escribe `zones.exposure`. `GET /exposure` sirve puntos por distrito; los polígonos quedan para después.)*
- [x] **Riesgo por zona × mes** (`zone_monthly_risk` del contexto): exposición de la zona × temporada de lluvias (noviembre a abril en el norte) × probabilidad de escenario → `data/processed/zone_monthly_risk.parquet`. *(`scripts/zone_monthly_risk.py`: exposición × forma de la temporada de lluvias de NASA POWER (MERRA-2, 2001-2025), porque PISCO en el IRI ahora pide login. La probabilidad del escenario no se multiplica aquí: el motor ya la aplica. Octubre sale algo alto en la costa por la resolución de la grilla.)*
- [x] **`GET /planning/zones`** para gerentes regionales: llama a `plan_zones` de Matías (mock mientras tanto), con filtro por región o agencia. *(Con la cartera de demostración de `datasets/demo.py` hasta tener la de la Caja; filtro por zona.)*
- [x] **`early_warning` y `grace_period`** en los esquemas de `POST /schedules` y aviso al equipo de React del cambio de nombres (`seasonal`, `seasonal_plan_b`).
- [ ] **Cartera sintética**: cargar los datos de la Caja (o generarlos con las fuentes públicas si no traen giro y zona; incluir clientes **sin RUC**) en Supabase. Función `load_portfolio()` para el backtest de Matías y `POST /portfolio/simulation` conectado.
- [x] **Guardar cada evaluación** en Supabase **sin bloquear** la respuesta: si falla, se registra en el log y se responde igual. *(`BackgroundTasks` en `POST /schedules`, que devuelve `evaluation_id`; `app/db/evaluations.py`. `advisor_id` en null hasta que esté Supabase Auth.)*
- [x] **Plan B ofrecido y aceptado**: migración `20261203000004_plan_b_offer` y `GET`/`POST /evaluations/{id}/plan-b` (`offer`, `accept`, `reject`, `confirm`). Al aceptar o confirmar, la respuesta recuerda revisar el sobreendeudamiento. *(Falta: que el frontend lo consuma y llenar `advisor_id` y `changed_by` con la sesión de Supabase Auth.)*
- [x] **Estado ENFEN de respaldo** en `data/fallback/` (último comunicado) y respuestas de ejemplo para `OFFLINE_MODE=true`. *(`scripts/enfen_bulletins.py` lee los 108 comunicados y guarda el vigente, N.° 21-2026: alerta, extraordinario; la API lo usa si Supabase no responde.)*
- [ ] **Despliegue en el VPS**: Docker y Compose instalados, `.env` descifrado con la clave como variable de entorno, catálogo DuckDB construido, API detrás de HTTPS (Caddy o el proxy que tenga el VPS) y URL entregada al equipo de React.
  - *Terminado cuando:* el frontend desplegado consume la API del VPS.
  - *(Preparado: `compose.prod.yaml` con Caddy y HTTPS automático, probado en local, y la guía [despliegue.md](../despliegue.md). Falta el VPS y el dominio de la API.)*

**✅ Integración 2 (con Matías y el equipo de React):** ensayo completo de los 4 puntos de la demo contra el VPS.

- [ ] **Plan B ofrecido y aceptado** (experto financiero): estados `offered`, `accepted`, `rejected`, `confirmed` en Supabase (migración nueva) y endpoints para que el asesor envíe la simulación y confirme. Antes de confirmar, la respuesta recuerda revisar sobreendeudamiento (créditos nuevos en otras entidades). El motor no activa nada solo.

## Bloque 3 · Si sobra tiempo

- [ ] ETL `scripts/pisco_rainfall.py` (NetCDF con xarray): lluvia por zona en 1998, 2017 y 2023, para combinar con el disparador del plan B.
- [ ] Datos de contagio: giro → giro proveedor y su exposición (SUNAT).
- [x] **`POST /restructuring/simulation`** (si se aprueba): expone `reschedule` y `refinance` de Matías para créditos que ya existen.

---

## Lo que necesitas de Matías
| Qué | Cuándo | Mientras tanto |
| --- | --- | --- |
| `generate_schedules` y `scenario_probabilities` | Bloque 1 | `ScheduleResult` de prueba con la forma del contrato |
| Backtest de cartera (`domain/portfolio.py`) | Bloque 2 | ~~Mock de `/portfolio/simulation`~~ conectado |
| `plan_zones` | Bloque 2 | ~~Mock de `/planning/zones`~~ conectado |

## Lo que Matías necesita de ti
| Qué | Cuándo | Mientras tanto, él usa |
| --- | --- | --- |
| `contract.py` acordado | Bloque 0 | — (se hace juntos) |
| Estacionalidad por giro, `base_probabilities`, `enfen_adjustment` reales | Bloque 1 | Fixture `DataContext` sintético |
| `zone_monthly_risk` real | Bloque 2 | Fixture con riesgo alto de noviembre a abril |
| Cartera sintética cargada | Bloque 2 | Cartera sintética generada en el test |
