"""Carga la cartera sintética en Supabase (`portfolio_loans`).

Lee data/processed/portfolio.parquet (scripts/synthetic_portfolio.py), o la copia
data/fallback/portfolio.json si no hay Parquet, y hace upsert por id con las funciones
de app/db/portfolio.py, en una sola transacción. Los créditos sintéticos que ya no están
en el archivo se borran: volver a cargarlo deja la tabla igual (idempotente).

Antes de escribir, valida que todo giro y toda zona estén en el catálogo cargado
(data/processed o data/fallback): la tabla tiene FK a `business_types` y `zones`, que
carga scripts/load_catalogs.py.

La conexión sale de `DATABASE_URL` (app.config); nunca se imprime.

Uso (desde backend/):
    uv run python -m scripts.load_portfolio --dry-run  # valida y cuenta, sin conectarse
    uv run python -m scripts.load_portfolio            # carga en la base de DATABASE_URL
"""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

import psycopg

from app.config import get_settings
from app.datasets.context import load_data
from app.datasets.portfolio import JSON_NAME, PARQUET_NAME, read_portfolio_file
from app.db.portfolio import PortfolioLoanRow, delete_stale_portfolio, upsert_portfolio

logger = logging.getLogger("load_portfolio")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def portfolio_path(data_dir: Path = DATA_DIR) -> Path:
    """El Parquet procesado, o la copia JSON si no está."""
    parquet = data_dir / "processed" / PARQUET_NAME
    return parquet if parquet.is_file() else data_dir / "fallback" / JSON_NAME


def validate(rows: Sequence[PortfolioLoanRow], business_types: set[str], zones: set[str]) -> None:
    """Ids únicos, un solo origen y todo giro y zona dentro del catálogo."""
    errors = [
        *(
            f"giro desconocido: {r.loan.business_type}"
            for r in rows
            if r.loan.business_type not in business_types
        ),
        *(f"zona desconocida: {r.loan.zone}" for r in rows if r.loan.zone not in zones),
    ]
    if len({r.id for r in rows}) != len(rows):
        errors.append("ids repetidos")
    if len({r.source for r in rows}) > 1:
        errors.append("más de un source en el archivo")
    if errors:
        raise ValueError("Cartera inconsistente: " + "; ".join(sorted(set(errors))))


def load(conn: psycopg.Connection, rows: Sequence[PortfolioLoanRow]) -> int:
    """Upsert de la cartera y borrado de lo viejo del mismo origen; devuelve cuántos borró."""
    if not rows:
        raise ValueError("La cartera está vacía: no se carga nada")
    with conn.transaction():
        upsert_portfolio(conn, rows)
        return delete_stale_portfolio(conn, rows, rows[0].source)


def main() -> None:
    parser = argparse.ArgumentParser(description="Carga la cartera sintética en Supabase")
    parser.add_argument("--dry-run", action="store_true", help="valida sin conectarse a la base")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    path = portfolio_path()
    rows = read_portfolio_file(path)
    catalog = load_data(DATA_DIR)
    if catalog.is_demo:
        raise SystemExit("Sin catálogo real en data/: correr antes scripts/sunat_registry.py")
    validate(rows, {t.id for t in catalog.business_types}, {z.id for z in catalog.zones})
    logger.info(
        "%s: %d créditos, %d sin RUC, S/ %.0f",
        path.name,
        len(rows),
        sum(not r.has_ruc for r in rows),
        sum(r.loan.amount for r in rows),
    )
    if args.dry_run:
        logger.info("--dry-run: no se escribió nada")
        return

    database_url = get_settings().database_url
    if database_url is None:
        raise SystemExit("Falta DATABASE_URL (ver docs/entorno.md)")
    with psycopg.connect(
        database_url.get_secret_value(), connect_timeout=10, application_name="uwuntu-etl"
    ) as conn:
        deleted = load(conn, rows)
    logger.info("Cartera cargada; %d créditos viejos borrados", deleted)


if __name__ == "__main__":
    main()
