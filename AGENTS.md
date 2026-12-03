# AGENTS.md

Guía del repositorio para agentes de IA y para quien llegue nuevo al equipo. Explica qué es cada parte, cómo se ejecuta y qué reglas no se rompen. **Antes de tocar código, leer las convenciones de la carpeta donde se trabaja.**

## Qué es este proyecto

**Cajathon Caja Trujillo 2026 · Desafío NEG-01 · Equipo UWUNTU.** Cronogramas de pago a la medida de cada negocio (formal o informal) que resisten la temporada y el clima:
- Un **cronograma estacional**, ajustado a la temporada del giro, al ciclo productivo (con período de gracia) y a los ingresos del hogar.
- Un **plan B de reserva** que solo se activa con el aviso oficial del ENFEN, y solo en zonas con alto riesgo de impacto.
- Una **alerta temprana** para créditos nuevos y una vista de **planificación** para gerentes regionales.

Documentos de referencia:

| Documento | Para qué |
| --- | --- |
| [README.md](README.md) | Plan del backend, contrato de la API y cómo funciona cada pieza |
| [STACK.md](STACK.md) | Tecnologías, versiones y reglas por pieza (el contrato técnico) |
| [docs/entrevista-mentor.md](docs/entrevista-mentor.md) | Decisiones de diseño tras la entrevista con el mentor |
| [docs/backend/](docs/backend/README.md) | Reparto de tareas del backend y contrato `tipos.py` entre motor y API |
| [docs/entorno.md](docs/entorno.md) | Variables de entorno cifradas con dotenvx |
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
│   │   ├── datos/        carga al arrancar: DuckDB, Parquet, fallback offline
│   │   └── agente/       LLM: conversación → perfil, cronograma → explicación
│   ├── scripts/          ETL: un script por fuente pública → data/processed/*.parquet
│   ├── data/             raw/ (no versionado), processed/, fallback/
│   └── tests/            espejo de app/
├── frontend/             React + Vite + TypeScript (lo trabaja el equipo de frontend)
│   ├── CONVENCIONES.md   ← leer antes de tocar el frontend
│   └── src/              api/, features/ (auth, evaluacion, planificacion, cartera, exposicion), components/, hooks/, lib/
├── database/             DuckDB (catálogo sobre los Parquet) y su servicio de Docker Compose
├── supabase/migrations/  esquema de Supabase (PostgreSQL), aplicado con `npx supabase db push`
├── docs/                 documentación del equipo
├── .env.equipo           variables compartidas, las secretas cifradas con dotenvx (sí se versiona)
└── .env.example          referencia de variables (frontend y backend)
```

### Cada parte en una línea

| Parte | Qué hace | Tecnología | Dueño |
| --- | --- | --- | --- |
| `backend/app/api`, `schemas` | Expone el motor por HTTP y define el contrato OpenAPI | FastAPI, Pydantic v2 | Jeffry |
| `backend/app/domain` | Calcula los 3 cronogramas, P(atraso), VP, gracia, plan B, alerta y planificación | NumPy, SciPy (`linprog` HiGHS) | Matías (`tipos.py` compartido) |
| `backend/app/db` | Lee y escribe en Supabase: catálogos, estado ENFEN, cartera, evaluaciones | psycopg 3 + pool | Jeffry |
| `backend/app/datos` | Arma el `ContextoDatos` del motor al arrancar, con respaldo offline | DuckDB, pandas, pyarrow | Jeffry |
| `backend/app/agente` | Extrae el perfil del cliente y explica el resultado; nunca decide la cuota | SDK `anthropic` | Jeffry |
| `backend/scripts` | ETL de SUNAT, BCRP, ENFEN, ICEN, CENEPRED, MIDAGRI, PISCO | pandas, geopandas, xarray | Jeffry |
| `database/` | Catálogo DuckDB con una vista por Parquet | DuckDB, Docker Compose | Jeffry |
| `supabase/` | Esquema y autenticación de la base principal | Supabase CLI | Backend + JuanDiego (Auth) |
| `frontend/` | Pantallas del asesor y de los gerentes regionales | React, Vite, TypeScript | Equipo de frontend |

## Cómo ejecutar

```bash
# Variables (una vez, y después de cada cambio en .env.equipo): ver docs/entorno.md
npx -y @dotenvx/dotenvx@2.38.2 decrypt -f .env.equipo --stdout --no-armor --no-native > .env

# Backend
cd backend && uv sync && uv run uvicorn app.main:app --reload    # http://localhost:8000/docs
uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest

# Frontend (cuando exista la base de Vite)
cd frontend && pnpm install && pnpm dev                          # http://localhost:5173
```

## Reglas que no se rompen

1. **Secretos:** nunca se versionan `.env`, `.env.keys`, contraseñas ni API keys. Las variables compartidas van en `.env.equipo`, y las secretas, cifradas (`docs/entorno.md`).
2. **Configuración de herramientas de IA:** nunca se suben `.claude/`, `CLAUDE.md`, `.cursor/`, `.mcp.json` ni similares. Ya están en `.gitignore`; si aparecen en `git status`, algo está mal.
3. **El LLM no decide la cuota:** solo extrae el perfil y explica. La cuota la decide el optimizador.
4. **Garantías del motor**, siempre con test: `VP ≥ VP fijo`; cuota mínima fuera del período de gracia; plan B solo con disparador y solo en zonas de alto riesgo.
5. **Factores internos en el cronograma, factores externos en el plan B:** el Niño no baja las cuotas por adelantado.
6. **Privacidad:** el motor y el LLM nunca reciben nombres, DNI ni RUC. SUNAT solo agregado por zona y rubro. No se exige RUC al cliente.
7. **La exposición de una zona sirve para diseñar el crédito, nunca para negarlo.**
8. **La demo no depende de internet:** si Supabase o el LLM fallan, la API responde con `data/fallback/` (`OFFLINE_MODE`).
9. **El contrato manda:** cualquier cambio en `backend/app/schemas/` o en `domain/tipos.py` se avisa antes del commit (al equipo de frontend o al otro integrante del backend).
10. **La propuesta entregada no se modifica.**

## Forma de trabajo

- **Todo se trabaja en `main`**, con commits pequeños: `git pull --rebase` antes de cada push, y los checks deben pasar.
- Commits en español y en imperativo (`agrega …`, `corrige …`), sin líneas de atribución a herramientas.
- Cada carpeta tiene un dueño (tabla de arriba): si hace falta tocar la de otro, se avisa primero.
- Si una tarea depende de algo que aún no existe, se usa el mock o la fixture del contrato y se sigue: nunca se espera.
