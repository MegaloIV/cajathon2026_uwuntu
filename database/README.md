# database/

Todo lo relacionado con las bases de datos del backend.

| Base | Rol | Dónde se configura |
| --- | --- | --- |
| **Supabase** (PostgreSQL 17 en la nube) | **Principal**: catálogos, cartera sintética, estado ENFEN, evaluaciones | Conexión: `DATABASE_URL` en `.env`. Esquema: [`../supabase/migrations/`](../supabase/migrations/) |
| **DuckDB** | Consultas sobre los datos públicos pesados (Parquet), de solo lectura | [`duckdb/`](duckdb/) |

```text
database/
├── compose.yaml              # servicio del catálogo DuckDB; se incluye desde el compose.yaml de la raíz
├── .env.example              # variables que van en el .env de la raíz
└── duckdb/
    ├── build_catalog.py      # construye el catálogo: una vista por Parquet + vistas derivadas
    └── views/                # vistas derivadas en SQL (NN_nombre.sql), ver _plantilla.sql.example
supabase/
└── migrations/               # esquema de la base de datos en Supabase (CLI de Supabase)
```

---

## Supabase

Supabase está desplegado en la nube: **no tiene contenedor** en nuestro Docker Compose. La API se conecta con la cadena de conexión que da el botón **Connect** del proyecto.

### Obtener la cadena de conexión

1. Abrir el proyecto en el dashboard de Supabase y pulsar **Connect** (arriba).
2. Elegir **Session pooler** y copiar la cadena:
   ```text
   postgresql://postgres.[PROJECT-REF]:[YOUR-PASSWORD]@aws-[N]-[REGION].pooler.supabase.com:5432/postgres
   ```
3. Reemplazar `[YOUR-PASSWORD]` por la contraseña de la base de datos. Si nadie la tiene: *Project Settings → Database → Reset database password*.
4. Agregar `?sslmode=require` al final y ponerla en `DATABASE_URL` del `.env` de la raíz.

### Por qué Session pooler

| Opción del Connect | ¿La usamos? | Motivo |
| --- | --- | --- |
| **Session pooler** (puerto 5432) | ✅ **Sí** | Funciona por IPv4 (Docker y la mayoría de VPS), admite *prepared statements* y es la que Supabase recomienda para backends persistentes en redes IPv4 |
| Direct connection (`db.[REF].supabase.co`) | ❌ | Solo IPv6, salvo pagar el complemento IPv4. La red por defecto de Docker es IPv4: no conecta |
| Transaction pooler (puerto 6543) | ❌ | Está pensado para funciones serverless y no admite *prepared statements*, que psycopg usa |

### Reglas de conexión
- **psycopg con un pool pequeño** (`DB_POOL_MAX=5`): el Session pooler tiene un límite de conexiones por proyecto que comparten todos los que se conectan.
- **SSL obligatorio** (`sslmode=require`).
- La contraseña y `DATABASE_URL` **solo en el `.env` del servidor**. Nunca en el repositorio ni en el frontend.
- El frontend React **no** se conecta a Supabase: todo pasa por nuestra API.
- **La demo no depende de Supabase**: catálogos, estado ENFEN y perfiles se cargan al arrancar y tienen copia en `data/fallback/`. Si Supabase no responde, la API sigue calculando cronogramas (`OFFLINE_MODE`).

### Migraciones (esquema)
Cada cambio de tablas es un archivo SQL en `supabase/migrations/`, creado y aplicado con la CLI de Supabase (vía `npx`, no hace falta instalarla). **Nadie cambia tablas a mano desde el dashboard.**

```bash
npx supabase migration new create_catalogs              # crea supabase/migrations/<fecha>_create_catalogs.sql

# Sin login ni link: con DATABASE_URL del .env (desde la raíz del repositorio)
set -a; . ./.env; set +a
npx supabase db push --remote="$DATABASE_URL" --dry-run # qué se aplicaría
npx supabase db push --remote="$DATABASE_URL"           # aplica las que falten
npx supabase migration list --remote="$DATABASE_URL"    # cuáles están aplicadas
```

- Supabase registra las migraciones aplicadas en su esquema `supabase_migrations`, así que `db push` nunca repite una.
- **Antes de aplicar, `--dry-run`**, y probar el SQL en un Postgres desechable si la migración es grande. Una migración aplicada **no se edita**: se corrige con otra nueva.
- **Primero a `main`, después a Supabase**: si alguien aplica una migración que no está en `main`, el `db push` de los demás falla porque la base tiene una versión que su carpeta no tiene.
- Nombres de tablas, columnas y valores en inglés, iguales a los del contrato de la API ([`backend/CONVENCIONES.md` §4](../backend/CONVENCIONES.md#4-estilo-de-código)).

| Migración | Qué crea |
| --- | --- |
| `20261203000001_perfiles` | `perfiles` (1:1 con `auth.users`), su RLS y el trigger que la llena al registrarse |
| `20261203000002_rol_gerente_regional` | Roles de gerencia en `perfiles.rol` |
| `20261203000003_create_base` | `zones`, `business_types`, `zone_business_types` (conteo SUNAT agregado), `enfen_status` (historial) con la vista `enfen_status_current`, y `evaluations`. RLS: con sesión se leen catálogos, ENFEN y las evaluaciones propias; solo la API escribe |
| `20261203000004_plan_b_offer` | `evaluations.plan_b_status` (`not_offered` → `offered` → `accepted`/`rejected`; `accepted` → `confirmed`) y `plan_b_status_history` (quién, cuándo, de qué estado a cuál, nota), con check de transiciones válidas. RLS: cada asesor lee el historial de sus evaluaciones; solo la API escribe |
| `20261203000005_portfolio` | `portfolio_loans`: cartera de créditos (hoy sintética, `is_synthetic`) con FK a `business_types` y `zones`, monto, plazo, TEA, mes de inicio, el perfil del cliente en columnas (`ClientProfile`) y `has_ruc`; sin nombres, DNI ni RUC. Checks: monto > 0, plazo > 0, TEA entre 0 y 1, meses 1..12, inicio el día 1. RLS: con sesión se lee; solo la API escribe. La carga `backend/scripts/load_portfolio.py` |
| `20261203000006_plan_b_revert` | Estado `reverted` y transición `confirmed → reverted`: si el cliente ya no quiere el plan B confirmado, vuelve el cronograma original y queda en el historial ([entrevista sobre el ciclo del negocio](../docs/entrevista-ciclo-negocio.md), decisión 8) |
| `20261204000007_roles_asesor_gerente` | Dos roles en `perfiles.rol`: `asesor` (antes `analista`) y `gerente` (antes `supervisor`, `gerente_negocios` y `gerente_regional`, que tenían los mismos permisos). Convierte los perfiles que ya existen |
| `20261204000008_perfiles_region` | `perfiles.region` (null = ve todas las regiones; con valor, uno de `zones.region`: gerente regional, la API le muestra solo esa región). Un trigger rechaza regiones que no estén en `zones`. Nadie cambia su propio rol ni su región: el usuario solo puede actualizar `nombre` y `agencia` de su perfil (privilegio por columna). Corrige la política de 000001, que fallaba con "infinite recursion" en cualquier actualización del perfil |
| `20261204000009_restructuring_requests` | `restructuring_requests` (nueva evaluación, opciones y opción elegida en `jsonb`, `client_requested` obligatorio en true, `overindebtedness_checked`, `status` `requested` → `offered` → `accepted`/`rejected`; `accepted` → `confirmed`, y al confirmar `contract_number`, `contract` y `confirmed_at`) y `restructuring_status_history` (quién, cuándo, de qué estado a cuál, nota; el alta como `null → requested`), con checks de transiciones y de confirmación. RLS: cada asesor lee las suyas; solo la API escribe |
| `20261204000010_restructuring_zone` | `restructuring_requests.zone_id` (referencia a `zones`, con índice por zona y fecha): la zona del negocio de cada solicitud de reprogramación. Admite null solo por las filas anteriores; la API la exige en cada solicitud nueva. Con ella, el gerente regional ve solo las solicitudes de zonas de su región (como en `evaluations`). RLS y grants sin cambios |

### Comprobar la conexión

```bash
uv run --with "psycopg[binary]" python -c "import os, psycopg; print(psycopg.connect(os.environ['DATABASE_URL']).execute('select version()').fetchone()[0])"
```

---

## DuckDB

DuckDB **no es un servidor**: es una librería que corre dentro del proceso que la usa. Por eso no hay un contenedor de DuckDB funcionando todo el tiempo. Lo que hay es un **catálogo**: un archivo `.duckdb` con una vista por cada Parquet.

```text
backend/data/                     (en los contenedores: /data)
├── processed/*.parquet           ← los escriben los scripts de ETL
└── duckdb/uwuntu.duckdb          ← lo escribe build_catalog.py; la API lo lee
```

**Flujo:**
1. Los scripts de ETL escriben `processed/<name>.parquet`. El nombre debe ir en `snake_case`.
2. `build_catalog.py` crea la vista `<nombre>` para cada Parquet y luego ejecuta `views/*.sql` en orden. Si una vista derivada depende de un Parquet que todavía no existe, la omite con un aviso.
3. La API abre el catálogo **en solo lectura** y fija la carpeta de los Parquet:

```python
conn = duckdb.connect("/data/duckdb/uwuntu.duckdb", read_only=True)
conn.execute("SET file_search_path = '/data/processed'")
conn.execute("SELECT * FROM companies_by_district_sector").df()
```

**Reglas:**
- **Un solo proceso escribe:** el que construye el catálogo. La API siempre usa `read_only=True`. Varios procesos pueden leer a la vez.
- El catálogo se construye en un archivo temporal y se reemplaza al final, así nunca se lee a medio construir. Después de reconstruirlo, se reinicia la API para que lo vuelva a abrir.
- Las vistas usan rutas relativas, así el mismo catálogo sirve en tu máquina y en el contenedor.
- Las vistas derivadas siempre usan `CREATE OR REPLACE VIEW`, porque el catálogo se reconstruye entero cada vez.

### Con Docker Compose

El [`compose.yaml`](../compose.yaml) de la **raíz** incluye este archivo y define la API, que lee el `.env` (con `DATABASE_URL` de Supabase) y monta `./backend/data` en `/data` en solo lectura: el mismo directorio que usa `duckdb-catalogo`.

```bash
docker compose --profile etl run --rm duckdb-catalogo     # (re)construye el catálogo
docker compose restart api                                # para que la API abra el catálogo nuevo
```

Las rutas de `HOST_DATA_DIR` en el `.env` se resuelven **desde `database/`** (así funciona `include`). En el `compose.yaml` de la raíz, la misma carpeta es `./backend/data`.

### Sin Docker

```bash
uv run --with duckdb python database/duckdb/build_catalog.py            # DATA_DIR=backend/data por defecto
uv run --with duckdb python database/duckdb/build_catalog.py --strict   # falla si alguna vista se omitió
```
