# scripts/

ETL: **un script por fuente**. Cada uno lee de `data/raw/` (o descarga) y escribe `data/processed/<nombre>.parquet` en `snake_case`. Después se reconstruye el catálogo DuckDB (`database/README.md`).

Se ejecutan con el grupo `etl`: `uv run --group etl python scripts/<fuente>.py`. Los que importan `scripts.*` o `app.*` se ejecutan con `-m`: `uv run python -m scripts.sunat_registry`. Lista de fuentes y prioridades: sección 5 del README de la raíz.

## Catálogo de giros y zonas

```bash
uv run python scripts/districts.py               # límites de los 84 distritos (o --offline)
uv run python -m scripts.sunat_registry          # ≈ 20 s, lee el zip del padrón en streaming
uv run python -m scripts.load_catalogs --dry-run # valida sin conectarse
uv run python -m scripts.load_catalogs           # carga en Supabase (DATABASE_URL)
uv run python scripts/export_fallback.py         # copia las tablas chicas a data/fallback/
```

## Cartera sintética

```bash
uv run python -m scripts.synthetic_portfolio            # < 1 s: 600 créditos, semilla 2026 → portfolio.parquet y data/fallback/portfolio.json
uv run python -m scripts.synthetic_portfolio --n 1000 --seed 7 --no-ruc-share 0.8   # otro tamaño, semilla o proporción sin RUC
uv run python -m scripts.load_portfolio --dry-run       # valida contra el catálogo y cuenta, sin conectarse
uv run python -m scripts.load_portfolio                 # carga en Supabase (DATABASE_URL), en una transacción
```

Necesita el catálogo (`sunat_registry.py`) y la temporada BCRP (`bcrp_sectors.py`). `load_portfolio` hace upsert por id (los ids salen de la semilla) y borra los créditos sintéticos que ya no están en el archivo: cargar dos veces deja la tabla igual. Antes hay que cargar los catálogos (`load_catalogs`), porque `portfolio_loans` tiene FK a `zones` y `business_types`. Método, supuestos y tiempos: [fuentes-datos-etl.md, 2.10](../../docs/backend/fuentes-datos-etl.md#210-cartera-sintética-portfolio_loans).

## ENFEN y años análogos

```bash
uv run --group etl python scripts/enfen_bulletins.py   # comunicados ENFEN (PDF, pdfplumber) → enfen_adjustment y estado vigente
uv run python -m scripts.shock_analogs                 # caída por sector en 1998, 2017 y 2023 → shock
```

Ambos aceptan `--offline` para usar las copias de `data/raw/`.

## Modelo bayesiano (fuera de línea)

```bash
uv run --group bayes python -m scripts.bayes_seasonality   # ≈ 3 min: temporada y σ del ingreso por sector → sector_seasonality_bayes y sector_income_volatility
uv run python scripts/export_fallback.py                   # copia las dos tablas a data/fallback/
```

Necesita `bcrp_series.parquet` (`bcrp_sectors.py`) y el grupo `bayes` (PyMC). Modelo, priors y diagnósticos: [fuentes-datos-etl.md, 2.12](../../docs/backend/fuentes-datos-etl.md#212-modelo-bayesiano-de-la-temporada-y-la-volatilidad-sector_seasonality_bayes-sector_income_volatility).

## Exposición y riesgo por zona × mes

```bash
uv run python scripts/cenepred.py                # ≈ 350 MB de CENEPRED la primera vez; el cruce tarda ≈ 40 s
uv run python scripts/cenepred.py --offline      # usa la última copia de data/raw/
uv run --group etl python scripts/zone_rainfall.py  # ≈ 3 min: recorte de CHIRPS v3.0 por rangos de bytes (netCDF4)
uv run python scripts/zone_rainfall.py --offline    # usa el recorte de data/raw/ (no necesita el grupo etl)
uv run python scripts/zone_monthly_risk.py       # forma de CHIRPS si existe; si no, NASA POWER (o --offline)
uv run python -m scripts.load_catalogs --dry-run # ahora también carga zones.exposure si existe zone_exposure.parquet
uv run python scripts/export_fallback.py         # copia zone_exposure y zone_monthly_risk a data/fallback/
```

`cenepred.py` necesita antes `districts.parquet` (`districts.py`) y la copia de Overture en `data/raw/`; `zone_rainfall.py` necesita `districts.parquet` e `icen_summers.parquet` (`icen.py`) y escribe `zone_rainfall_climatology.parquet` (1991-2020) y `zone_rainfall_analogs.parquet` (enero a abril de 1998, 2017 y 2023, con el cociente sobre la climatología); correrlo antes de `zone_monthly_risk.py` para que la forma de la temporada salga de CHIRPS. `zone_monthly_risk.py` necesita `zone_exposure.parquet`. Método y límites: [fuentes-datos-etl.md, 2.4 y 2.5](../../docs/backend/fuentes-datos-etl.md#24-zone_exposure-peligro-de-inundación-o-huaico-por-distrito-0-a-1).

## Lluvia de la temporada en curso (cada mes)

```bash
uv run --group etl python -m scripts.zone_rainfall_current        # ≈ 1 min: CHIRPS final y preliminar de noviembre al último mes completo
uv run python -m scripts.zone_rainfall_current --offline          # usa el recorte de data/raw/ (no necesita el grupo etl)
uv run --group etl python -m scripts.zone_rainfall_current --season-start 2025   # ensayo con otra temporada (noviembre de 2025 a abril de 2026)
uv run python scripts/export_fallback.py                          # copia zone_rainfall_current a data/fallback/
```

**Cuándo correrlo:** una vez al mes, a partir del **día 3** (el preliminar de un mes sale el día 2 del siguiente; el final, hacia la tercera semana), de noviembre a mayo. Cada corrida reemplaza la tabla con la temporada completa hasta el último mes completo, y el preliminar se reemplaza solo por el final cuando este sale. Hay que volver a copiar el respaldo y reiniciar la API (se carga al arrancar). Necesita `districts.parquet` (`districts.py`) y `zone_rainfall_climatology.parquet` (`zone_rainfall.py`). Escribe `zone_rainfall_current.parquet` y la API lo usa como señal informativa de "impacto confirmado por lluvia" (umbral 2.0 en la costa árida y 1.75 en el resto, al cierre de febrero, marzo o abril): [fuentes-datos-etl.md, 2.5](../../docs/backend/fuentes-datos-etl.md#25-zone_monthly_risk-probabilidad-de-impacto-por-zona-y-mes). El preliminar se lee con Pillow, que llega con `pdfplumber` en el grupo `etl`.

## Contagio por proveedores

```bash
uv run python scripts/supplier_links.py          # valida la tabla manual y calcula la exposición del proveedor
```

La tabla giro → giro proveedor es manual y versionada: `data/fallback/supplier_business_types.json` (`business_type`, `supplier_business_type`, `rationale`, `source`). El script la valida contra el catálogo (falla si un giro no existe, está repetido o le falta la justificación o la fuente) y escribe `supplier_exposure.parquet`, con la exposición del proveedor ponderada por empresas activas y un índice de co-ubicación. Necesita antes `sunat_companies.parquet` (`sunat_registry.py`) y `zone_exposure.parquet` (`cenepred.py`). `context.py` lee la tabla directamente; no hace falta correr el script para que la API la use. Método y resultado: [fuentes-datos-etl.md, 2.7](../../docs/backend/fuentes-datos-etl.md#27-supplier_business_type-contagio-por-proveedores-bloque-3).

## Actividad principal de cada zona

```bash
uv run python scripts/zone_main_activity.py      # < 1 s: mezcla de giros por zona, HHI y temporada de la zona
uv run python scripts/export_fallback.py         # copia zone_main_activity y zone_activity_seasonality a data/fallback/
```

Necesita antes `sunat_companies.parquet`, `business_types.parquet` y `zones.parquet` (`sunat_registry.py`), y también `sector_seasonality.parquet` (`bcrp_sectors.py`). De las tres últimas tablas usa la copia de `data/fallback/` si falta el Parquet. Escribe `zone_main_activity.parquet`, con la actividad principal, las 3 principales, el HHI, la amplitud de la temporada y `reliable` (al menos 30 empresas con giro identificado, `MIN_IDENTIFIED_COMPANIES`). También escribe `zone_activity_seasonality.parquet`, con 12 factores por zona. La API las lee con `app/datasets/zone_activity.py`. Método, resultado y propuesta para el motor: [fuentes-datos-etl.md, 2.11](../../docs/backend/fuentes-datos-etl.md#211-actividad-principal-de-la-zona-zone_main_activity).

## Descargas a mano (`data/raw/`)

Los datos crudos no se versionan. Cada uno descarga lo que necesita en `backend/data/raw/` y anota la fecha en el nombre del archivo; el script la guarda en la columna `downloaded_on`.

| Fuente | Archivo | Descargado | Cómo |
| --- | --- | --- | --- |
| Padrón reducido RUC (SUNAT) | `padron_reducido_ruc_AAAA-MM-DD.zip` (≈ 400 MB; dentro, un `.txt` de 1.6 GB) | 03/12/2026 | Abajo |
| Límites distritales (HDX COD-AB, IGN) | `hdx_cod_ab_peru_AAAA-MM-DD.shp.zip` (≈ 43 MB) | 03/12/2026 | Lo descarga `scripts/districts.py` |
| Alto Trujillo (OpenStreetMap, relación 21119880) | `osm_alto_trujillo_AAAA-MM-DD.geojson` | 03/12/2026 | Lo descarga `districts.py` desde Nominatim |
| Overture Maps, negocios de Perú | `overture_places_peru_<versión>.parquet` (≈ 50 MB, 465 mil negocios) | 03/12/2026, versión 2026-11-18.0 | Abajo |
| Escenario de riesgo FEN de CENEPRED (SIGRID, escenario climático 13) | `cenepred_fen_scenario_AAAA-MM-DD.shape.zip` (≈ 350 MB) | 03/12/2026 | Lo descarga `scripts/cenepred.py` |
| Climatología de lluvia de NASA POWER (MERRA-2) | `nasa_power_climatology_AAAA-MM-DD.json` (≈ 10 KB) | 03/12/2026 | Lo descarga `scripts/zone_monthly_risk.py` |
| Lluvia mensual CHIRPS v3.0 (UCSB), recorte de La Libertad, enero de 1991 a abril de 2023 | `chirps_v3_monthly_la_libertad_AAAA-MM-DD.npz` (≈ 3 MB) | 03/12/2026 | Lo descarga `scripts/zone_rainfall.py` (lee solo el recuadro del NetCDF mundial de 8.3 GB) |

**Padrón SUNAT.** Se actualiza a diario ([página oficial](https://www.sunat.gob.pe/descargaPRR/mrc137_padron_reducido.html)):

```bash
cd backend/data/raw
curl -fL -o "padron_reducido_ruc_$(date +%F).zip" https://www2.sunat.gob.pe/padron_reducido_ruc.zip
```

**Overture Maps (tema *places*).** Sale una versión al mes; las publicadas se ven en `https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/`. Se baja solo Perú con DuckDB: primero el recuadro del país (lee unas pocas partes del archivo mundial) y después el filtro por país, porque el recuadro también toma franjas de Ecuador, Colombia, Brasil, Bolivia y Chile:

```bash
cd backend
uv run python - <<'PY'
import duckdb
release = "2026-11-18.0"
src = f"s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*.parquet"
con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region = 'us-west-2';")
con.execute(f"""
COPY (
  SELECT * FROM read_parquet('{src}')
  WHERE bbox.xmin BETWEEN -81.5 AND -68.5 AND bbox.ymin BETWEEN -18.5 AND 0.1
    AND addresses[1].country = 'PE'
) TO 'data/raw/overture_places_peru_{release}.parquet' (FORMAT parquet, COMPRESSION zstd)
""")
PY
```

