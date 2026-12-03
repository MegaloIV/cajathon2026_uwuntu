"""Carga los catálogos de zonas y giros (y los conteos SUNAT) en Supabase.

Lee data/processed/zones.parquet, business_types.parquet y sunat_companies.parquet
(scripts/sunat_registry.py) y hace upsert en `zones`, `business_types` y
`zone_business_types` con las funciones de app/db/catalogs.py, en una sola transacción.
Los conteos SUNAT que ya no salen en el padrón se borran. Si existe
zone_exposure.parquet (scripts/cenepred.py), también actualiza `zones.exposure` y
`zones.exposure_method`; si no, la exposición de las zonas no se toca.

La conexión sale de `DATABASE_URL` (app.config); nunca se imprime.

Uso (desde backend/):
    uv run python -m scripts.load_catalogs --dry-run  # valida y cuenta, sin conectarse
    uv run python -m scripts.load_catalogs            # carga en la base de DATABASE_URL
"""

import argparse
import logging
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import psycopg

from app.config import get_settings
from app.db.catalogs import (
    BusinessTypeRow,
    ZoneBusinessTypeRow,
    ZoneExposureRow,
    ZoneRow,
    delete_stale_zone_business_types,
    update_zone_exposure,
    upsert_business_types,
    upsert_zone_business_types,
    upsert_zones,
)
from scripts.bcrp_sectors import SECTORS

logger = logging.getLogger("load_catalogs")

PROCESSED = Path(__file__).resolve().parent.parent / "data" / "processed"


@dataclass(frozen=True)
class Catalogs:
    zones: list[ZoneRow]
    business_types: list[BusinessTypeRow]
    zone_business_types: list[ZoneBusinessTypeRow]
    zone_exposure: list[ZoneExposureRow] = field(default_factory=list)


def to_catalogs(
    zones: pd.DataFrame,
    business_types: pd.DataFrame,
    companies: pd.DataFrame,
    exposure: pd.DataFrame | None = None,
) -> Catalogs:
    """Filas para la base a partir de los Parquet del ETL."""
    return Catalogs(
        zones=[
            ZoneRow(
                id=r["id"],
                name=r["name"],
                province=r["province"],
                region=r["region"],
                ubigeo=r["ubigeo"],
                lon=float(r["lon"]),
                lat=float(r["lat"]),
            )
            for r in zones.to_dict("records")
        ],
        business_types=[
            BusinessTypeRow(id=r["id"], name=r["name"], bcrp_sector=r["bcrp_sector"])
            for r in business_types.to_dict("records")
        ],
        zone_business_types=[
            ZoneBusinessTypeRow(
                zone_id=r["zone"],
                business_type_id=r["business_type"],
                active_companies=int(r["active_companies"]),
            )
            for r in companies.to_dict("records")
        ],
        zone_exposure=[]
        if exposure is None
        else [
            ZoneExposureRow(
                zone_id=r["zone"],
                exposure=float(r["exposure"]),
                exposure_method=r["exposure_method"],
            )
            for r in exposure.to_dict("records")
        ],
    )


def validate(c: Catalogs) -> None:
    """Toda zona y giro de los conteos existe y todo giro tiene un sector BCRP conocido."""
    zone_ids = {z.id for z in c.zones}
    type_ids = {b.id for b in c.business_types}
    sectors = {s.sector for s in SECTORS}
    errors = [
        *(
            f"zona desconocida: {r.zone_id}"
            for r in c.zone_business_types
            if r.zone_id not in zone_ids
        ),
        *(
            f"giro desconocido: {r.business_type_id}"
            for r in c.zone_business_types
            if r.business_type_id not in type_ids
        ),
        *(
            f"sector BCRP desconocido: {b.bcrp_sector}"
            for b in c.business_types
            if b.bcrp_sector not in sectors
        ),
        *(
            f"exposición de zona desconocida: {e.zone_id}"
            for e in c.zone_exposure
            if e.zone_id not in zone_ids
        ),
        *(
            f"exposición fuera de 0..1: {e.zone_id}"
            for e in c.zone_exposure
            if not 0 <= e.exposure <= 1
        ),
    ]
    if errors:
        raise ValueError("Catálogos inconsistentes: " + "; ".join(sorted(set(errors))))


def load(conn: psycopg.Connection, c: Catalogs) -> int:
    """Upsert de los tres catálogos y la exposición; devuelve cuántos conteos viejos se borraron."""
    with conn.transaction():
        upsert_zones(conn, c.zones)
        update_zone_exposure(conn, c.zone_exposure)
        upsert_business_types(conn, c.business_types)
        upsert_zone_business_types(conn, c.zone_business_types)
        return delete_stale_zone_business_types(conn, c.zone_business_types)


def read_catalogs(processed: Path = PROCESSED) -> Catalogs:
    """Lee los Parquet de data/processed/ (la exposición, solo si existe)."""
    exposure_path = processed / "zone_exposure.parquet"
    return to_catalogs(
        pd.read_parquet(processed / "zones.parquet"),
        pd.read_parquet(processed / "business_types.parquet"),
        pd.read_parquet(processed / "sunat_companies.parquet"),
        pd.read_parquet(exposure_path) if exposure_path.is_file() else None,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Carga zonas y giros en Supabase")
    parser.add_argument("--dry-run", action="store_true", help="valida sin conectarse a la base")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    catalogs = read_catalogs()
    validate(catalogs)
    logger.info(
        "%d zonas, %d giros, %d conteos por zona y giro, %d exposiciones",
        len(catalogs.zones),
        len(catalogs.business_types),
        len(catalogs.zone_business_types),
        len(catalogs.zone_exposure),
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
        deleted = load(conn, catalogs)
    logger.info("Catálogos cargados; %d conteos viejos borrados", deleted)


if __name__ == "__main__":
    main()
