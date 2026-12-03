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
npx supabase login                                 # una vez, abre el navegador
npx supabase link --project-ref <PROJECT-REF>      # una vez por máquina; pide la contraseña de la BD
npx supabase migration new crear_catalogos         # crea supabase/migrations/<fecha>_crear_catalogos.sql
npx supabase db push                               # aplica a Supabase las migraciones que falten
npx supabase migration list                        # ver cuáles están aplicadas
```

Supabase registra las migraciones aplicadas en su esquema `supabase_migrations`, así que `db push` nunca repite una.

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

En el `compose.yaml` de la **raíz** del repositorio:

```yaml
include:
  - database/compose.yaml

services:
  api:
    # ...
    env_file: .env                                    # incluye DATABASE_URL de Supabase
    volumes:
      - ${HOST_DATA_DIR:-./backend/data}:/data:ro     # mismo directorio que usa duckdb-catalogo
```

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
