"""Catálogos en Supabase: zonas, giros y empresas activas por zona y giro (SUNAT agregado).

Esquema: supabase/migrations/20261203000003_create_base.sql. Los carga
scripts/load_catalogs.py desde los Parquet de scripts/sunat_registry.py.

La exposición de cada zona (`exposure`, `exposure_method`) sale de scripts/cenepred.py y
se escribe con `update_zone_exposure`: el upsert de zonas no la toca.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from psycopg import Connection

SUNAT_SOURCE = "sunat_registry"  # valor de zone_business_types.source que carga este ETL


@dataclass(frozen=True)
class ZoneRow:
    id: str
    name: str
    province: str
    region: str
    ubigeo: str | None = None
    lon: float | None = None
    lat: float | None = None
    exposure: float = 0.0
    exposure_method: str | None = None


@dataclass(frozen=True)
class BusinessTypeRow:
    id: str
    name: str
    bcrp_sector: str


@dataclass(frozen=True)
class ZoneBusinessTypeRow:
    zone_id: str
    business_type_id: str
    active_companies: int
    source: str = SUNAT_SOURCE


@dataclass(frozen=True)
class ZoneExposureRow:
    zone_id: str
    exposure: float
    exposure_method: str


_SELECT_ZONES = """
select id, name, province, region, ubigeo, lon, lat, exposure, exposure_method
from public.zones
order by id
"""

_SELECT_BUSINESS_TYPES = """
select id, name, bcrp_sector
from public.business_types
order by id
"""

_SELECT_ZONE_BUSINESS_TYPES = """
select zone_id, business_type_id, active_companies, source
from public.zone_business_types
order by zone_id, business_type_id
"""

_UPSERT_ZONE = """
insert into public.zones (id, name, province, region, ubigeo, lon, lat)
values (%s, %s, %s, %s, %s, %s, %s)
on conflict (id) do update set
  name = excluded.name,
  province = excluded.province,
  region = excluded.region,
  ubigeo = excluded.ubigeo,
  lon = excluded.lon,
  lat = excluded.lat,
  updated_at = now()
"""

_UPSERT_BUSINESS_TYPE = """
insert into public.business_types (id, name, bcrp_sector)
values (%s, %s, %s)
on conflict (id) do update set
  name = excluded.name,
  bcrp_sector = excluded.bcrp_sector,
  updated_at = now()
"""

_UPSERT_ZONE_BUSINESS_TYPE = """
insert into public.zone_business_types (zone_id, business_type_id, active_companies, source)
values (%s, %s, %s, %s)
on conflict (zone_id, business_type_id) do update set
  active_companies = excluded.active_companies,
  source = excluded.source,
  updated_at = now()
"""

_DELETE_STALE_ZONE_BUSINESS_TYPES = """
delete from public.zone_business_types t
where t.source = %s
  and not exists (
    select 1
    from unnest(%s::text[], %s::text[]) as k (zone_id, business_type_id)
    where k.zone_id = t.zone_id and k.business_type_id = t.business_type_id
  )
"""


_UPDATE_ZONE_EXPOSURE = """
update public.zones z set
  exposure = k.exposure,
  exposure_method = k.exposure_method,
  updated_at = now()
from unnest(%s::text[], %s::double precision[], %s::text[]) as k (id, exposure, exposure_method)
where z.id = k.id
"""


def fetch_zones(conn: Connection) -> list[ZoneRow]:
    """Todas las zonas, ordenadas por id."""
    return [ZoneRow(*row) for row in conn.execute(_SELECT_ZONES).fetchall()]


def fetch_business_types(conn: Connection) -> list[BusinessTypeRow]:
    """Todos los giros, ordenados por id."""
    return [BusinessTypeRow(*row) for row in conn.execute(_SELECT_BUSINESS_TYPES).fetchall()]


def fetch_zone_business_types(conn: Connection) -> list[ZoneBusinessTypeRow]:
    """Empresas activas por zona y giro."""
    rows = conn.execute(_SELECT_ZONE_BUSINESS_TYPES).fetchall()
    return [ZoneBusinessTypeRow(*row) for row in rows]


def upsert_zones(conn: Connection, zones: Sequence[ZoneRow]) -> None:
    """Agrega o actualiza zonas; no cambia su exposición."""
    with conn.cursor() as cur:
        cur.executemany(
            _UPSERT_ZONE,
            [(z.id, z.name, z.province, z.region, z.ubigeo, z.lon, z.lat) for z in zones],
        )


def upsert_business_types(conn: Connection, business_types: Sequence[BusinessTypeRow]) -> None:
    """Agrega o actualiza giros."""
    with conn.cursor() as cur:
        cur.executemany(
            _UPSERT_BUSINESS_TYPE, [(b.id, b.name, b.bcrp_sector) for b in business_types]
        )


def upsert_zone_business_types(conn: Connection, rows: Sequence[ZoneBusinessTypeRow]) -> None:
    """Agrega o actualiza los conteos por zona y giro."""
    with conn.cursor() as cur:
        cur.executemany(
            _UPSERT_ZONE_BUSINESS_TYPE,
            [(r.zone_id, r.business_type_id, r.active_companies, r.source) for r in rows],
        )


def delete_stale_zone_business_types(
    conn: Connection, keep: Sequence[ZoneBusinessTypeRow], source: str = SUNAT_SOURCE
) -> int:
    """Borra los conteos de `source` que ya no están en `keep`; devuelve cuántos borró."""
    cur = conn.execute(
        _DELETE_STALE_ZONE_BUSINESS_TYPES,
        (source, [r.zone_id for r in keep], [r.business_type_id for r in keep]),
    )
    return cur.rowcount


def update_zone_exposure(conn: Connection, rows: Sequence[ZoneExposureRow]) -> int:
    """Actualiza la exposición de las zonas que ya existen; devuelve cuántas cambió."""
    cur = conn.execute(
        _UPDATE_ZONE_EXPOSURE,
        (
            [r.zone_id for r in rows],
            [r.exposure for r in rows],
            [r.exposure_method for r in rows],
        ),
    )
    return cur.rowcount
