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

## ENFEN y años análogos

```bash
uv run --group etl python scripts/enfen_bulletins.py   # comunicados ENFEN (PDF, pdfplumber) → enfen_adjustment y estado vigente
uv run python -m scripts.shock_analogs                 # caída por sector en 1998, 2017 y 2023 → shock
```

Ambos aceptan `--offline` para usar las copias de `data/raw/`.

## Exposición y riesgo por zona × mes

```bash
uv run python scripts/cenepred.py                # ≈ 350 MB de CENEPRED la primera vez; el cruce tarda ≈ 40 s
uv run python scripts/cenepred.py --offline      # usa la última copia de data/raw/
uv run python scripts/zone_monthly_risk.py       # climatología de NASA POWER (o --offline)
uv run python -m scripts.load_catalogs --dry-run # ahora también carga zones.exposure si existe zone_exposure.parquet
uv run python scripts/export_fallback.py         # copia zone_exposure y zone_monthly_risk a data/fallback/
```

`cenepred.py` necesita antes `districts.parquet` (`districts.py`) y la copia de Overture en `data/raw/`; `zone_monthly_risk.py` necesita `zone_exposure.parquet`. Método y límites: [fuentes-datos-etl.md, 2.4 y 2.5](../../docs/backend/fuentes-datos-etl.md#24-zone_exposure-peligro-de-inundación-o-huaico-por-distrito-0-a-1).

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

