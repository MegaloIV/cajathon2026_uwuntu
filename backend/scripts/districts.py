"""ETL de límites distritales: los distritos de La Libertad (una zona = un distrito).

Fuentes:
- HDX, *Peru - Subnational Administrative Boundaries* (COD-AB de OCHA con los límites del
  Instituto Geográfico Nacional, IGN; licencia CC BY-IGO). Capa `per_admin3` (distritos),
  con el código `adm3_pcode` = "PE" + UBIGEO del INEI. Vigente desde el 14/07/2020.
- OpenStreetMap (ODbL), para los distritos creados después de 2020 que no están en HDX:
  Alto Trujillo (UBIGEO 130112), que se separó de El Porvenir. Su polígono sale de la
  relación OSM 21119880 (etiqueta `pe:ubigeo=130112`) y se resta de los distritos de HDX
  con los que se superpone, para que ningún punto quede en dos distritos.

Los nombres de HDX vienen sin tildes; se agregan con `ACCENTED_NAMES`. El `id` de cada
zona es el nombre en ASCII, en minúsculas y con guiones bajos (`el_porvenir`).

Usa DuckDB con la extensión `spatial` (no hace falta el grupo `etl`; la extensión se
descarga la primera vez).

Salida: data/processed/districts.parquet (GeoParquet) con `ubigeo`, `id`, `name`,
`province`, `region`, `lon`, `lat` (punto dentro del polígono), `geometry` (WKB,
EPSG:4326), `source` y `downloaded_on`.

Uso (desde backend/):
    uv run python scripts/districts.py            # descarga y guarda copia en data/raw/
    uv run python scripts/districts.py --offline  # usa la última copia de data/raw/
"""

import argparse
import json
import logging
import re
import unicodedata
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import duckdb
import pandas as pd

logger = logging.getLogger("districts")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HDX_URL = (
    "https://data.humdata.org/dataset/54fc7f4d-f4c0-4892-91f6-2fe7c1ecf363/resource/"
    "61faa8d6-fbfa-4d44-a94d-8f3b0241277a/download/per_admin_boundaries.shp.zip"
)
NOMINATIM_LOOKUP = (
    "https://nominatim.openstreetmap.org/lookup?osm_ids=R{relation}"
    "&format=geojson&polygon_geojson=1&extratags=1"
)
HDX_SOURCE = "HDX COD-AB Perú (límites del IGN), capa per_admin3"
OSM_SOURCE = "OpenStreetMap (ODbL), relación {relation}"

REGION = "La Libertad"
REGION_UBIGEO = "13"
EXPECTED_DISTRICTS = 84  # 83 de HDX + Alto Trujillo
ZONE_ID = re.compile(r"^[a-z0-9_]+$")


@dataclass(frozen=True)
class OsmDistrict:
    """Distrito creado después de la versión de HDX: su polígono sale de OSM."""

    ubigeo: str
    relation: int
    name: str
    province: str


OSM_DISTRICTS: tuple[OsmDistrict, ...] = (
    OsmDistrict("130112", 21119880, "Alto Trujillo", "Trujillo"),
)

# HDX escribe los nombres sin tildes; estos son los que las llevan (INEI, Wikipedia).
ACCENTED_NAMES: dict[str, str] = {
    "Bolivar": "Bolívar",
    "Cachicadan": "Cachicadán",
    "Chepen": "Chepén",
    "Gran Chimu": "Gran Chimú",
    "Julcan": "Julcán",
    "Ongon": "Ongón",
    "Paijan": "Paiján",
    "Pias": "Pías",
    "Razuri": "Rázuri",
    "San Jose": "San José",
    "Sanagoran": "Sanagorán",
    "Sanchez Carrion": "Sánchez Carrión",
    "Sarin": "Sarín",
    "Victor Larco Herrera": "Víctor Larco Herrera",
    "Viru": "Virú",
}


def zone_id(name: str) -> str:
    """'Víctor Larco Herrera' → 'victor_larco_herrera'."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def accented(name: str) -> str:
    """Nombre con tildes si está en ACCENTED_NAMES; si no, el mismo."""
    return ACCENTED_NAMES.get(name, name)


def check_osm_feature(feature: dict[str, Any], district: OsmDistrict) -> str:
    """GeoJSON del polígono de OSM, tras comprobar que trae el UBIGEO esperado."""
    tags = feature["properties"].get("extratags") or {}
    if tags.get("pe:ubigeo") != district.ubigeo:
        raise ValueError(
            f"La relación OSM {district.relation} no tiene pe:ubigeo={district.ubigeo}: "
            f"{tags.get('pe:ubigeo')!r}"
        )
    if feature["geometry"]["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"La relación OSM {district.relation} no es un polígono")
    return json.dumps(feature["geometry"])


def build_metadata(hdx: pd.DataFrame) -> pd.DataFrame:
    """Nombre, provincia e id de cada distrito: los de HDX más los de OSM_DISTRICTS."""
    rows = [
        {"ubigeo": r["ubigeo"], "name": accented(r["name"]), "province": accented(r["province"])}
        for r in hdx.to_dict("records")
    ]
    rows += [{"ubigeo": d.ubigeo, "name": d.name, "province": d.province} for d in OSM_DISTRICTS]
    meta = pd.DataFrame(rows).sort_values("ubigeo", ignore_index=True)
    meta["id"] = meta["name"].map(zone_id)
    meta["region"] = REGION
    validate_metadata(meta)
    return meta


def validate_metadata(meta: pd.DataFrame) -> None:
    """UBIGEO e id únicos y válidos."""
    if meta["ubigeo"].duplicated().any():
        raise ValueError(f"UBIGEO repetidos: {meta.loc[meta['ubigeo'].duplicated(), 'ubigeo']}")
    if meta["id"].duplicated().any():
        raise ValueError(f"ids repetidos: {sorted(meta.loc[meta['id'].duplicated(), 'id'])}")
    bad = [i for i in meta["id"] if not ZONE_ID.match(i)]
    if bad:
        raise ValueError(f"ids inválidos: {bad}")
    if not meta["ubigeo"].str.fullmatch(REGION_UBIGEO + r"\d{4}").all():
        raise ValueError("Hay UBIGEO fuera de La Libertad o sin 6 dígitos")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;").fetchall()
    return con


def read_hdx(con: duckdb.DuckDBPyConnection, hdx_zip: Path) -> None:
    """Tabla `hdx`: distritos de La Libertad de la capa per_admin3."""
    con.execute(
        """
        create or replace table hdx as
        select substr(adm3_pcode, 3) as ubigeo, adm3_name as name, adm2_name as province, geom
        from ST_Read(?)
        where adm1_pcode = ?
        """,
        [f"/vsizip/{hdx_zip}/per_admin3.shp", f"PE{REGION_UBIGEO}"],
    ).fetchall()


def read_osm(con: duckdb.DuckDBPyConnection, geojson: dict[str, str]) -> None:
    """Tabla `osm`: polígonos de los distritos nuevos (UBIGEO → GeoJSON)."""
    con.execute("create or replace table osm (ubigeo varchar, geom geometry)").fetchall()
    for ubigeo, geometry in geojson.items():
        con.execute(
            "insert into osm select ?, ST_GeomFromGeoJSON(?)", [ubigeo, geometry]
        ).fetchall()


_BUILD = """
create or replace table districts as
with carved as (
    -- cada distrito de HDX sin la parte que ahora es de un distrito nuevo
    select h.ubigeo,
           coalesce(ST_Difference(h.geom, (select ST_Union_Agg(o.geom) from osm o
                                           where ST_Intersects(o.geom, h.geom))), h.geom) as geom,
           exists (select 1 from osm o where ST_Intersects(o.geom, h.geom)) as carved
    from hdx h
),
merged as (
    select ubigeo, geom, case when carved then ? else ? end as source from carved
    union all
    select ubigeo, geom, ? from osm
),
polygons as (
    select ubigeo, ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3)) as geom, source
    from merged
)
select p.ubigeo, m.id, m.name, m.province, m.region,
       ST_X(ST_PointOnSurface(p.geom)) as lon, ST_Y(ST_PointOnSurface(p.geom)) as lat,
       p.geom as geometry, p.source, ?::date as downloaded_on
from polygons p join meta m using (ubigeo)
order by p.ubigeo
"""


def build_districts(
    con: duckdb.DuckDBPyConnection, meta: pd.DataFrame, osm_source: str, downloaded_on: date
) -> None:
    """Tabla `districts` a partir de `hdx`, `osm` y los metadatos."""
    con.register("meta", meta)
    con.execute(
        _BUILD,
        [
            f"{HDX_SOURCE}, menos los distritos nuevos de OSM",
            HDX_SOURCE,
            osm_source,
            downloaded_on,
        ],
    ).fetchall()


def check_districts(con: duckdb.DuckDBPyConnection, expected: int = EXPECTED_DISTRICTS) -> None:
    """Cantidad, polígonos válidos, punto dentro y sin superposiciones."""
    n, invalid, outside = con.execute(
        """
        select count(*),
               count(*) filter (where ST_IsEmpty(geometry) or not ST_IsValid(geometry)),
               count(*) filter (where not ST_Intersects(ST_Point(lon, lat), geometry))
        from districts
        """
    ).fetchall()[0]
    if n != expected:
        raise ValueError(f"Se esperaban {expected} distritos y salieron {n}")
    if invalid or outside:
        raise ValueError(f"{invalid} geometrías inválidas y {outside} puntos fuera del polígono")
    overlap = con.execute(
        """
        select coalesce(max(ST_Area(ST_Intersection(a.geometry, b.geometry))), 0)
        from districts a join districts b
          on a.ubigeo < b.ubigeo and ST_Intersects(a.geometry, b.geometry)
        """
    ).fetchall()[0][0]
    # En grados²: 1e-6 ≈ 0.012 km² en Trujillo. Solo bordes compartidos o astillas.
    if overlap > 1e-6:
        raise ValueError(f"Distritos superpuestos (área máxima {overlap:.2e} grados²)")


def write_districts(con: duckdb.DuckDBPyConnection, out: Path) -> None:
    """Escribe la tabla `districts` como GeoParquet (geometría en WKB)."""
    con.table("districts").write_parquet(str(out), compression="zstd")


def _download(url: str, dest: Path) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310  (https comprobado)
        dest.write_bytes(r.read())
    logger.info("Descargado %s", dest.name)


def _latest_raw(pattern: str) -> Path:
    files = sorted((DATA_DIR / "raw").glob(pattern))
    if not files:
        raise SystemExit(f"No hay {pattern} en data/raw/: corre el script sin --offline")
    return files[-1]


def _raw_paths(offline: bool) -> tuple[Path, dict[str, Path], date]:
    """Archivos crudos (HDX y uno por distrito de OSM) y la fecha de descarga."""
    raw = DATA_DIR / "raw"
    if offline:
        hdx_zip = _latest_raw("hdx_cod_ab_peru_*.shp.zip")
        downloaded_on = date.fromisoformat(
            hdx_zip.name.removeprefix("hdx_cod_ab_peru_").removesuffix(".shp.zip")
        )
        osm = {d.ubigeo: _latest_raw(f"osm_{zone_id(d.name)}_*.geojson") for d in OSM_DISTRICTS}
        return hdx_zip, osm, downloaded_on

    downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
    hdx_zip = raw / f"hdx_cod_ab_peru_{downloaded_on.isoformat()}.shp.zip"
    _download(HDX_URL, hdx_zip)
    osm: dict[str, Path] = {}
    for d in OSM_DISTRICTS:
        osm[d.ubigeo] = raw / f"osm_{zone_id(d.name)}_{downloaded_on.isoformat()}.geojson"
        _download(NOMINATIM_LOOKUP.format(relation=d.relation), osm[d.ubigeo])
    return hdx_zip, osm, downloaded_on


def main() -> None:
    parser = argparse.ArgumentParser(description="Distritos de La Libertad (HDX + OSM)")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    hdx_zip, osm_paths, downloaded_on = _raw_paths(args.offline)
    by_ubigeo = {d.ubigeo: d for d in OSM_DISTRICTS}
    osm_geojson = {
        ubigeo: check_osm_feature(json.loads(path.read_text())["features"][0], by_ubigeo[ubigeo])
        for ubigeo, path in osm_paths.items()
    }

    con = _connect()
    read_hdx(con, hdx_zip)
    read_osm(con, osm_geojson)
    hdx = con.execute("select ubigeo, name, province from hdx").df()
    meta = build_metadata(hdx)
    relations = ", ".join(str(d.relation) for d in OSM_DISTRICTS)
    build_districts(con, meta, OSM_SOURCE.format(relation=relations), downloaded_on)
    check_districts(con)

    out = DATA_DIR / "processed" / "districts.parquet"
    write_districts(con, out)
    logger.info(
        "%d distritos (%d de HDX, %d de OSM) → %s", len(meta), len(hdx), len(osm_geojson), out.name
    )


if __name__ == "__main__":
    main()
