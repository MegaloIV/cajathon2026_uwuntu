"""Construye el catálogo DuckDB del proyecto.

1. Crea una vista por cada archivo Parquet de `<DATA_DIR>/processed/`
   (nombre de la vista = nombre del archivo, p. ej. `sunat_empresas.parquet` -> `sunat_empresas`).
2. Ejecuta, en orden alfabético, las vistas derivadas de `database/duckdb/views/*.sql`.
   Si una falla porque todavía falta algún Parquet, se omite con un aviso.

Las vistas usan rutas relativas resueltas con `file_search_path`, así el mismo catálogo
sirve en tu máquina y dentro del contenedor. Quien abra el catálogo debe ejecutar antes:

    SET file_search_path = '<DATA_DIR>/processed';

El catálogo se escribe en un archivo temporal y se reemplaza al final, así la API
(que lo abre en solo lectura) nunca ve un catálogo a medio construir.

Variables de entorno:
    DATA_DIR     carpeta de datos (por defecto: backend/data)
    DUCKDB_PATH  ruta del catálogo (por defecto: <DATA_DIR>/duckdb/uwuntu.duckdb)

Uso:
    uv run --with duckdb python database/duckdb/build_catalog.py [--strict]

Con --strict termina con error si alguna vista derivada no se pudo crear.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import duckdb

VIEWS_DIR = Path(__file__).resolve().parent / "views"
VALID_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def main() -> int:
    strict = "--strict" in sys.argv[1:]
    data_dir = Path(os.environ.get("DATA_DIR", "backend/data")).resolve()
    processed = data_dir / "processed"
    db_path = Path(os.environ.get("DUCKDB_PATH", data_dir / "duckdb" / "uwuntu.duckdb")).resolve()

    if not processed.is_dir():
        print(f"ERROR: no existe la carpeta de datos procesados: {processed}", file=sys.stderr)
        return 1

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(".building.duckdb")
    tmp_path.unlink(missing_ok=True)

    conn = duckdb.connect(str(tmp_path))
    conn.execute(f"SET file_search_path = '{processed.as_posix()}'")

    # 1. Una vista por cada Parquet
    sources = 0
    for parquet in sorted(processed.glob("*.parquet")):
        name = parquet.stem
        if not VALID_NAME.match(name):
            print(f"AVISO: se omite '{parquet.name}': el nombre debe ser snake_case (a-z, 0-9, _)")
            continue
        conn.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{parquet.name}')")
        sources += 1
        print(f"  vista fuente   {name}")

    # 2. Vistas derivadas
    skipped = 0
    for sql_file in sorted(VIEWS_DIR.glob("*.sql")):
        try:
            conn.execute(sql_file.read_text(encoding="utf-8"))
            print(f"  vista derivada {sql_file.name}")
        except duckdb.Error as e:
            skipped += 1
            first_line = str(e).splitlines()[0]
            print(f"AVISO: se omite {sql_file.name}: {first_line}")

    conn.close()
    tmp_path.replace(db_path)
    print(f"Catálogo listo: {db_path} ({sources} fuentes, {skipped} vistas derivadas omitidas)")
    return 1 if (strict and skipped) else 0


if __name__ == "__main__":
    sys.exit(main())
