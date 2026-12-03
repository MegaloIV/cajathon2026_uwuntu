from collections.abc import Iterator

import psycopg
import pytest

from app.db.catalogs import (
    BusinessTypeRow,
    ZoneBusinessTypeRow,
    ZoneRow,
    delete_stale_zone_business_types,
    fetch_business_types,
    fetch_zone_business_types,
    fetch_zones,
    upsert_business_types,
    upsert_zone_business_types,
    upsert_zones,
)
from scripts.load_catalogs import Catalogs, load

PORVENIR = ZoneRow("el_porvenir", "El Porvenir", "Trujillo", "La Libertad", "130102", -78.98, -8.05)
CERCADO = ZoneRow("trujillo", "Trujillo", "Trujillo", "La Libertad", "130101", -79.02, -8.11)
FOOTWEAR = BusinessTypeRow("footwear", "Calzado", "footwear")
OTHER = BusinessTypeRow("other_business", "Otros negocios", "services")


@pytest.fixture
def catalog_conn(db_url) -> Iterator[psycopg.Connection]:
    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute(
            "truncate public.zone_business_types, public.zones, public.business_types cascade"
        )
        yield c


def test_empty_catalogs(catalog_conn):
    assert fetch_zones(catalog_conn) == []
    assert fetch_business_types(catalog_conn) == []
    assert fetch_zone_business_types(catalog_conn) == []


def test_upsert_inserts_then_updates_catalogs(catalog_conn):
    upsert_zones(catalog_conn, [PORVENIR, CERCADO])
    upsert_business_types(catalog_conn, [FOOTWEAR, OTHER])
    upsert_zone_business_types(catalog_conn, [ZoneBusinessTypeRow("el_porvenir", "footwear", 60)])

    upsert_zones(
        catalog_conn, [ZoneRow("el_porvenir", "El Porvenir (T)", "Trujillo", "La Libertad")]
    )
    upsert_business_types(
        catalog_conn, [BusinessTypeRow("footwear", "Calzado y cuero", "footwear")]
    )
    upsert_zone_business_types(catalog_conn, [ZoneBusinessTypeRow("el_porvenir", "footwear", 64)])

    assert [z.id for z in fetch_zones(catalog_conn)] == ["el_porvenir", "trujillo"]
    assert fetch_zones(catalog_conn)[0].name == "El Porvenir (T)"
    assert fetch_business_types(catalog_conn)[0] == BusinessTypeRow(
        "footwear", "Calzado y cuero", "footwear"
    )
    assert fetch_zone_business_types(catalog_conn) == [
        ZoneBusinessTypeRow("el_porvenir", "footwear", 64)
    ]


def test_zone_upsert_keeps_exposure(catalog_conn):
    upsert_zones(catalog_conn, [PORVENIR])
    catalog_conn.execute(
        "update public.zones set exposure = 0.8, exposure_method = 'cenepred' where id = %s",
        ("el_porvenir",),
    )
    upsert_zones(catalog_conn, [PORVENIR])
    (zone,) = fetch_zones(catalog_conn)
    assert (zone.exposure, zone.exposure_method) == (0.8, "cenepred")


def test_stale_counts_are_deleted_only_for_the_source(catalog_conn):
    upsert_zones(catalog_conn, [PORVENIR, CERCADO])
    upsert_business_types(catalog_conn, [FOOTWEAR, OTHER])
    keep = ZoneBusinessTypeRow("el_porvenir", "footwear", 64)
    stale = ZoneBusinessTypeRow("trujillo", "footwear", 21)
    other_source = ZoneBusinessTypeRow("trujillo", "other_business", 5, source="overture")
    upsert_zone_business_types(catalog_conn, [keep, stale, other_source])

    assert delete_stale_zone_business_types(catalog_conn, [keep]) == 1
    assert fetch_zone_business_types(catalog_conn) == [keep, other_source]


def test_rejects_invalid_ids_and_unknown_zones(catalog_conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        upsert_zones(
            catalog_conn, [ZoneRow("El Porvenir", "El Porvenir", "Trujillo", "La Libertad")]
        )
    upsert_business_types(catalog_conn, [FOOTWEAR])
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        upsert_zone_business_types(catalog_conn, [ZoneBusinessTypeRow("nowhere", "footwear", 1)])


def test_load_script_is_idempotent(catalog_conn, db_url):
    catalogs = Catalogs(
        zones=[PORVENIR, CERCADO],
        business_types=[FOOTWEAR, OTHER],
        zone_business_types=[
            ZoneBusinessTypeRow("el_porvenir", "footwear", 64),
            ZoneBusinessTypeRow("trujillo", "other_business", 999),
        ],
    )
    with psycopg.connect(db_url) as conn:
        assert load(conn, catalogs) == 0
    with psycopg.connect(db_url) as conn:
        assert load(conn, catalogs) == 0
    assert fetch_zone_business_types(catalog_conn) == catalogs.zone_business_types
    assert len(fetch_zones(catalog_conn)) == 2
