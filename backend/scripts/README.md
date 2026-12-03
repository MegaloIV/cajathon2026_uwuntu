# scripts/

ETL: **un script por fuente**. Cada uno lee de `data/raw/` (o descarga) y escribe `data/processed/<nombre>.parquet` en `snake_case`. Después se reconstruye el catálogo DuckDB (`database/README.md`).

Se ejecutan con el grupo `etl`: `uv run --group etl python scripts/<fuente>.py`. Lista de fuentes y prioridades: sección 5 del README de la raíz.

## Descargas a mano (`data/raw/`)

Los datos crudos no se versionan. Cada uno descarga lo que necesita en `backend/data/raw/` y anota la fecha en el nombre del archivo; el script la guarda en la columna `downloaded_on`.

| Fuente | Archivo | Descargado | Cómo |
| --- | --- | --- | --- |
| Padrón reducido RUC (SUNAT) | `padron_reducido_ruc_AAAA-MM-DD.zip` (≈ 400 MB; dentro, un `.txt` de 1.6 GB) | 03/12/2026 | Abajo |
| Overture Maps, negocios de Perú | `overture_places_peru_<versión>.parquet` (≈ 50 MB, 465 mil negocios) | 03/12/2026, versión 2026-11-18.0 | Abajo |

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

