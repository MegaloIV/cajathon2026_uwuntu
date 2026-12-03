# scripts/

ETL: **un script por fuente**. Cada uno lee de `data/raw/` (o descarga) y escribe `data/processed/<nombre>.parquet` en `snake_case`. Después se reconstruye el catálogo DuckDB (`database/README.md`).

Se ejecutan con el grupo `etl`: `uv run --group etl python scripts/<fuente>.py`. Lista de fuentes y prioridades: sección 5 del README de la raíz.
