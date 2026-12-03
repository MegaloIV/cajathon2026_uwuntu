# Tareas de Jeffry: plataforma, datos e integración

Dueño de: `backend/app/` (salvo `domain/`), `backend/scripts/`, `backend/data/`, `database/`, `supabase/`, Docker y despliegue. Reparto general y contrato con el motor: [README.md](README.md).

**Tu objetivo:** que el motor de Matías tenga datos reales **para cualquier giro y zona del padrón SUNAT**, que el frontend tenga una API estable desde la primera hora y que todo corra en el VPS.

---

## Bloque 0 · Esqueleto

- [ ] **Proyecto `backend/` con uv**: `pyproject.toml` con las dependencias de [STACK.md](../../STACK.md), grupos `dev`, `etl` y `bayes`, `.python-version` (3.13) y `uv.lock`.
  - *Terminado cuando:* `uv sync && uv run pytest` funciona en una máquina limpia.
- [ ] **`app/config.py`** con `pydantic-settings`: lee `../.env` y `.env` (las variables de [entorno.md](../entorno.md)).
- [ ] **FastAPI con `/health` y todos los endpoints de la sección 4 del README devolviendo mocks** con la forma exacta del contrato (`/api/v1/...`). CORS para `FRONTEND_ORIGIN`.
  - *Terminado cuando:* el equipo de React ve los endpoints en `/docs` y puede consumirlos.
- [ ] **`app/schemas/`**: modelos Pydantic de entrada y salida de cada endpoint. Son el contrato con el frontend: cualquier cambio se avisa antes del merge.
- [ ] **`app/domain/tipos.py`, junto con Matías** (contrato del motor, sección 2 del README).
- [ ] **Docker**: `backend/Dockerfile` (imagen uv, Python 3.13) y `compose.yaml` en la raíz que incluya `database/compose.yaml` y monte `backend/data` en `/data`.
  - *Terminado cuando:* `docker compose up` levanta la API y `/health` responde.
- [ ] **Compartir la clave de dotenvx con Matías** por un enlace de un solo uso, y guardar un respaldo en tu gestor de contraseñas.

## Bloque 1 · Funcionalidad crítica

- [ ] **Supabase**: cadena *Session pooler* en `.env.equipo` y primera migración (`npx supabase migration new crear_base`) con las tablas `giros`, `zonas`, `estado_enfen` (con historial) y `evaluaciones`.
- [ ] **`app/db/`**: pool de psycopg (`DB_POOL_MAX`) en el lifespan de FastAPI y funciones SQL para leer catálogos y leer/cambiar el estado ENFEN.
- [ ] **ETL `scripts/sunat_padron.py`** (padrón reducido RUC ya descargado): empresas activas por **distrito × rubro** (rubro estimado por palabras del nombre, como en el apartado 3 de la propuesta) → `data/processed/sunat_empresas.parquet`. **Solo agregados**: el Parquet no guarda RUC ni razón social.
- [ ] **Catálogos desde SUNAT**: los **giros** son los rubros detectados y las **zonas**, los distritos. Cada giro se asigna a un **sector BCRP** (agro, manufactura, comercio, servicios/turismo, etc.) en una tabla `giro_sector`. Carga en Supabase, copia en `data/fallback/` y endpoints `GET /catalogos/giros` y `/catalogos/zonas` reales.
- [ ] **ETL `scripts/bcrp_sectores.py`**: series mensuales de La Libertad por sector → `data/processed/estacionalidad_giro.parquet` (giro, 12 factores con promedio 1.0). Un giro sin serie propia usa la de su sector.
  - *Terminado cuando:* **todos** los giros del catálogo tienen estacionalidad, con un test que lo comprueba, y el catálogo DuckDB lo expone.
- [ ] **Tablas base de escenarios** (`prob_base` del ICEN y `ajuste_enfen` por estado) → Parquet. Si el ICEN no está a tiempo: una tabla fija documentada como supuesto.
- [ ] **`app/datos/contexto.py`**: arma el `ContextoDatos` real al arrancar, desde DuckDB y Supabase, con fallback a `data/fallback/` si Supabase no responde (`OFFLINE_MODE`).
  - *Terminado cuando:* un test recorre todos los giros y zonas del catálogo y ninguno falta en el contexto (exposición por defecto documentada para zonas sin capa CENEPRED).
- [ ] **Conectar `POST /cronogramas`** a `generar_cronogramas` de Matías: convertir el esquema Pydantic a `Solicitud`, y `Resultado` a la respuesta. Medir y devolver `tiempo_calculo_ms`.
- [ ] **`GET` y `PUT /enfen/estado`** reales: el `PUT` guarda en Supabase, actualiza el estado en memoria y el siguiente `POST /cronogramas` ya lo usa. `GET /escenarios` llama a `probabilidades_escenarios`.
- [ ] **Tests de la API** (`tests/api/`) con `TestClient`: forma de las respuestas y que el cambio de ENFEN cambie las probabilidades.

**✅ Integración 1 (con Matías):** `POST /cronogramas` real de punta a punta en menos de 5 s.

## Bloque 2 · Demo completa

- [ ] **Agente LLM** (`app/agente/`):
  - `perfil.py`: conversación → `PerfilCliente` (incluye **meses sin ingreso** del ciclo productivo y **otros ingresos del hogar**) con `client.messages.parse(..., output_format=...)`, `claude-opus-5-5`, esfuerzo `low` y timeout de unos 15 s. Antes de enviar, quitar nombres y documentos (DNI, RUC).
  - `explicacion.py`: cronograma → explicación en lenguaje simple.
  - Respaldo si falla: error claro para que el frontend muestre el formulario manual, y explicación por plantilla.
  - Endpoints `POST /perfil` y `POST /cronogramas/explicacion`.
- [ ] **Exposición** 🔁: ETL `scripts/cenepred.py` (susceptibilidad a inundación y huaico por zona), cruce con `sunat_empresas` usando geopandas → `data/processed/exposicion_zona.parquet` y GeoJSON. `GET /exposicion` real, para todas las zonas del catálogo.
- [ ] **Riesgo por zona × mes** (`riesgo_zona_mes` del contexto): exposición de la zona × temporada de lluvias (noviembre a abril en el norte) × probabilidad de escenario → `data/processed/riesgo_zona_mes.parquet`.
- [ ] **`GET /planificacion/zonas`** para gerentes regionales: llama a `planificar_zonas` de Matías (mock mientras tanto), con filtro por región o agencia.
- [ ] **`alerta_temprana` y `periodo_gracia`** en los esquemas de `POST /cronogramas` y aviso al equipo de React del cambio de nombres (`estacional`, `estacional_plan_b`).
- [ ] **Cartera sintética**: cargar los datos de la Caja (o generarlos con las fuentes públicas si no traen giro y zona; incluir clientes **sin RUC**) en Supabase. Función `cargar_cartera()` para el backtest de Matías y `POST /cartera/simulacion` conectado.
- [ ] **Guardar cada evaluación** en Supabase **sin bloquear** la respuesta: si falla, se registra en el log y se responde igual.
- [ ] **Estado ENFEN de respaldo** en `data/fallback/` (último comunicado) y respuestas de ejemplo para `OFFLINE_MODE=true`.
- [ ] **Despliegue en el VPS**: Docker y Compose instalados, `.env` descifrado con la clave como variable de entorno, catálogo DuckDB construido, API detrás de HTTPS (Caddy o el proxy que tenga el VPS) y URL entregada al equipo de React.
  - *Terminado cuando:* el frontend desplegado consume la API del VPS.

**✅ Integración 2 (con Matías y el equipo de React):** ensayo completo de los 4 puntos de la demo contra el VPS.

## Bloque 3 · Si sobra tiempo

- [ ] ETL `scripts/pisco_lluvia.py` (NetCDF con xarray): lluvia por zona en 1998, 2017 y 2023, para combinar con el disparador del plan B.
- [ ] Datos de contagio: giro → giro proveedor y su exposición (SUNAT).

---

## Lo que necesitas de Matías
| Qué | Cuándo | Mientras tanto |
| --- | --- | --- |
| `generar_cronogramas` y `probabilidades_escenarios` | Bloque 1 | `Resultado` de prueba con la forma del contrato |
| Backtest de cartera (`domain/cartera.py`) | Bloque 2 | Mock de `/cartera/simulacion` |
| `planificar_zonas` | Bloque 2 | Mock de `/planificacion/zonas` |

## Lo que Matías necesita de ti
| Qué | Cuándo | Mientras tanto, él usa |
| --- | --- | --- |
| `tipos.py` acordado | Bloque 0 | — (se hace juntos) |
| Estacionalidad por giro, `prob_base`, `ajuste_enfen` reales | Bloque 1 | Fixture `ContextoDatos` sintético |
| `riesgo_zona_mes` real | Bloque 2 | Fixture con riesgo alto de noviembre a abril |
| Cartera sintética cargada | Bloque 2 | Cartera sintética generada en el test |
