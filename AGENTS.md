# AGENTS.md

Guía del repositorio para agentes de IA y para quien llegue nuevo al equipo. Explica qué es cada parte, cómo se ejecuta y qué reglas no se rompen. **Antes de tocar código, leer las convenciones de la carpeta donde se trabaja.**

## Qué es este proyecto

**Cajathon Caja Trujillo 2026 · Desafío NEG-01 · Equipo UWUNTU.** Cronogramas de pago a la medida de cada negocio (formal o informal) que resisten la temporada y el clima:
- Un **cronograma estacional**, ajustado a la temporada del giro, al ciclo productivo (con período de gracia) y a los ingresos del hogar.
- Un **plan B de reserva** que se habilita con el aviso oficial del ENFEN, solo en zonas con alto riesgo de impacto, y que **se aplica solo si el cliente lo acepta**.
- Una **alerta temprana** para créditos nuevos y una vista de **planificación** para gerentes regionales.

Documentos de referencia:

| Documento | Para qué |
| --- | --- |
| [README.md](README.md) | Plan del backend, contrato de la API y cómo funciona cada pieza |
| [STACK.md](STACK.md) | Tecnologías, versiones y reglas por pieza (el contrato técnico) |
| [docs/entrevista-mentor.md](docs/entrevista-mentor.md) | Decisiones de diseño tras la entrevista con el mentor |
| [docs/entrevista-experto-financiero.md](docs/entrevista-experto-financiero.md) | Evaluación de crédito, reprogramación y refinanciamiento según el experto financiero |
| [docs/entrevista-ciclo-negocio.md](docs/entrevista-ciclo-negocio.md) | Qué significa adaptar el crédito al ciclo del negocio: ubicar al cliente en su ciclo, sustento para el comité |
| [docs/backend/](docs/backend/README.md) | Reparto de tareas del backend y contrato `contract.py` entre motor y API |
| [docs/entorno.md](docs/entorno.md) | Variables de entorno cifradas con dotenvx |
| [docs/avisos-frontend.md](docs/avisos-frontend.md) | **Avisos para el frontend:** cada cambio del contrato de la API, qué hay que hacer y qué está por venir |
| [docs/despliegue.md](docs/despliegue.md) | Despliegue en Google Cloud Run (el actual) y, como alternativa, en un VPS con Docker Compose y Caddy |
| [Propuesta_NEG-01_UWUNTU.md](Propuesta_NEG-01_UWUNTU.md) | Propuesta entregada. **No se modifica** |

## Mapa del repositorio

```text
.
├── backend/              API REST + motor de cálculo (Python 3.13, FastAPI, uv)
│   ├── CONVENCIONES.md   ← leer antes de tocar el backend
│   ├── app/
│   │   ├── main.py       app FastAPI y routers
│   │   ├── api/          endpoints /api/v1 (sin lógica de negocio)
│   │   ├── schemas/      modelos Pydantic = contrato con el frontend
│   │   ├── domain/       motor puro: escenarios, flujo, simulación, optimizador, gracia, plan B, alerta, cartera, planificación
│   │   ├── db/           Supabase con psycopg (SQL explícito, sin ORM)
│   │   ├── datasets/     carga al arrancar: DuckDB, Parquet, fallback offline
│   │   └── agent/        LLM: conversación → perfil, cronograma → explicación
│   ├── scripts/          ETL: un script por fuente pública → data/processed/*.parquet
│   ├── data/             raw/ (no versionado), processed/, fallback/
│   └── tests/            espejo de app/
├── frontend/             React + Vite + TypeScript (lo trabaja el equipo de frontend)
│   ├── CONVENCIONES.md   ← leer antes de tocar el frontend
│   └── src/              api/, features/ (auth, evaluation, planning, portfolio, exposure), components/, hooks/, lib/
├── database/             DuckDB (catálogo sobre los Parquet) y su servicio de Docker Compose
├── supabase/migrations/  esquema de Supabase (PostgreSQL), aplicado con `npx supabase db push`
├── docs/                 documentación del equipo
├── .githooks/            hooks de git del equipo: secretos, ruff, formato del commit
├── .github/workflows/    CI en GitHub Actions
├── .editorconfig         formato básico para cualquier editor
├── compose.yaml          Docker Compose: API (backend/Dockerfile) + catálogo DuckDB (database/compose.yaml)
├── compose.prod.yaml     producción en el VPS: agrega Caddy (HTTPS) delante de la API
├── deploy/               cloudrun/ (despliegue en Google Cloud Run) y el Caddyfile del VPS
├── .env.equipo           variables compartidas, las secretas cifradas con dotenvx (sí se versiona)
└── .env.example          referencia de variables (frontend y backend)
```

### Cada parte en una línea

| Parte | Qué hace | Tecnología | Dueño |
| --- | --- | --- | --- |
| `backend/app/api`, `schemas` | Expone el motor por HTTP y define el contrato OpenAPI | FastAPI, Pydantic v2 | Jeffry |
| `backend/app/domain` | Calcula los 3 cronogramas, P(atraso), VP, gracia, plan B, alerta y planificación | NumPy, SciPy (`linprog` HiGHS) | Matías (`contract.py` compartido) |
| `backend/app/db` | Lee y escribe en Supabase: catálogos, estado ENFEN, cartera, evaluaciones | psycopg 3 + pool | Jeffry |
| `backend/app/datasets` | Arma el `DataContext` del motor al arrancar, con respaldo offline | DuckDB, pandas, pyarrow | Jeffry |
| `backend/app/agent` | Extrae el perfil del cliente y explica el resultado; nunca decide la cuota | SDK `anthropic` | Jeffry |
| `backend/scripts` | ETL de SUNAT, BCRP, ENFEN, ICEN, CENEPRED, Overture, CHIRPS | pandas, DuckDB spatial, netCDF4 | Jeffry |
| `database/` | Catálogo DuckDB con una vista por Parquet | DuckDB, Docker Compose | Jeffry |
| `supabase/` | Esquema y autenticación de la base principal | Supabase CLI | Backend + JuanDiego (Auth) |
| `frontend/` | Pantallas del asesor y de los gerentes regionales | React, Vite, TypeScript | Equipo de frontend |

## Primera vez (cada clon)

```bash
git config core.hooksPath .githooks       # activa los hooks del equipo (secretos, ruff, mensaje de commit)
```
Después, generar el `.env` (abajo) e instalar el backend con `uv sync`.

## Cómo ejecutar

```bash
# Variables (una vez, y después de cada cambio en .env.equipo): ver docs/entorno.md
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env

# Backend
cd backend && uv sync && uv run uvicorn app.main:app --reload    # http://localhost:8000/docs
uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest

# Backend con Docker (como en el VPS), desde la raíz
docker compose up --build -d                                     # http://localhost:8000/docs
docker compose --profile etl run --rm duckdb-catalogo            # (re)construye el catálogo DuckDB

# Frontend (cuando exista la base de Vite)
cd frontend && pnpm install && pnpm dev                          # http://localhost:5173
```

## Reglas que no se rompen

1. **Secretos:** nunca se versionan `.env`, `.env.keys`, contraseñas ni API keys. Las variables compartidas van en `.env.equipo`, y las secretas, cifradas (`docs/entorno.md`).
2. **Configuración de herramientas de IA:** nunca se suben `.claude/`, `CLAUDE.md`, `.cursor/`, `.mcp.json` ni similares. Ya están en `.gitignore`; si aparecen en `git status`, algo está mal.
3. **El LLM no decide la cuota:** solo extrae el perfil y explica. La cuota la decide el optimizador.
4. **Garantías del motor**, siempre con test: `VP ≥ VP fijo`; cuota mínima fuera del período de gracia; plan B solo con disparador y solo en zonas de alto riesgo.
5. **Nada se reprograma sin el cliente:** el plan B y cualquier reprogramación se ofrecen con una simulación y se aplican solo si el cliente acepta. Nunca de oficio.
6. **Factores internos en el cronograma, factores externos en el plan B:** el Niño no baja las cuotas por adelantado.
7. **Privacidad:** el motor y el LLM nunca reciben nombres, DNI ni RUC. SUNAT solo agregado por zona y rubro. No se exige RUC al cliente.
8. **La exposición de una zona sirve para diseñar el crédito, nunca para negarlo.**
9. **La demo no depende de internet:** si Supabase o el LLM fallan, la API responde con `data/fallback/` (`OFFLINE_MODE`).
10. **El contrato manda:** cualquier cambio en `backend/app/schemas/` o en `domain/contract.py` se avisa antes del commit (al equipo de frontend o al otro integrante del backend). Los que afectan al frontend se anotan, en el mismo commit, en [`docs/avisos-frontend.md`](docs/avisos-frontend.md).
11. **La propuesta entregada no se modifica.**
12. **El código va en inglés; lo que leen las personas, en español:** clases, funciones, variables, archivos, campos del JSON, rutas y variables de entorno en inglés; docstrings, comentarios, mensajes, textos de la interfaz y documentación en español. Glosario en [`backend/CONVENCIONES.md` §4](backend/CONVENCIONES.md#4-estilo-de-código).

## Herramientas de calidad

| Herramienta | Archivo | Cuándo corre | Qué revisa |
| --- | --- | --- | --- |
| EditorConfig | `.editorconfig` | Al guardar en el editor | UTF-8, saltos LF, sangría (4 en Python, 2 en el resto) |
| Git | `.gitattributes` | Siempre | Saltos de línea LF también en Windows |
| Hook `pre-commit` | `.githooks/pre-commit` | Cada commit | Secretos y archivos prohibidos; ruff en el backend; prettier y eslint en el frontend |
| Hook `commit-msg` | `.githooks/commit-msg` | Cada commit | Formato del mensaje (abajo) |
| Revisión de secretos | `.githooks/revisar-secretos` | Hook y CI | Claves, cadenas de conexión, `.env`, `.env.keys`, configuración de IA, variables sin cifrar en `.env.equipo` |
| CI | `.github/workflows/ci.yml` | Cada push a `main` | Secretos, y lo completo: ruff, pyright y pytest del backend; imagen Docker de la API con `/health`; prettier, lint y build del frontend |

Detalle de las reglas de cada lado: [`backend/CONVENCIONES.md`](backend/CONVENCIONES.md) y [`frontend/CONVENCIONES.md`](frontend/CONVENCIONES.md). **Si CI falla en `main`, arreglarlo es la prioridad** de quien subió el commit.

## Commits

```text
<tipo>(<ámbito>): <descripción>

<cuerpo opcional: qué y por qué>
```

| Tipo | Para |
| --- | --- |
| `feat` | Funcionalidad nueva |
| `fix` | Corrección de un error |
| `refactor` | Cambio de código sin cambiar el comportamiento |
| `test` | Tests |
| `docs` | Documentación |
| `data` | Scripts de ETL o datos de respaldo |
| `perf` | Rendimiento |
| `build` | Dependencias, Docker |
| `ci` | GitHub Actions y hooks |
| `chore` | Mantenimiento que no encaja en lo anterior |

- **Ámbito** (opcional): `api`, `motor`, `db`, `datos`, `agente`, `etl`, `frontend`, `infra`, `docs`.
- **Descripción** en español, en minúsculas, en imperativo de tercera persona (`agrega`, `corrige`, `elimina`), sin punto final y con la primera línea de 72 caracteres como máximo.
- **Sin líneas de atribución** a herramientas de IA (`Co-Authored-By`, "Generated with…").
- Ejemplos: `feat(motor): agrega período de gracia parcial`, `fix(api): devuelve 422 si el giro no existe`, `data(etl): agrega padrón SUNAT por distrito y rubro`.

## Forma de trabajo

- **Todo se trabaja en `main`**, con commits pequeños: `git pull --rebase` antes de cada push, y los checks deben pasar.
- Cada carpeta tiene un dueño (tabla de arriba): si hace falta tocar la de otro, se avisa primero.
- Si una tarea depende de algo que aún no existe, se usa el mock o la fixture del contrato y se sigue: nunca se espera.
