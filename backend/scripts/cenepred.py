"""ETL de exposición por zona: peligro de inundación y de huaico donde están los negocios.

Fuente: CENEPRED, SIGRID, *Estudio de escenarios de riesgo por inundaciones y movimientos
en masa ante lluvias intensas asociadas al Fenómeno El Niño* (actualizado al 26/06/2026 con
el Informe Técnico N° 69-2026/SENAMHI-DMA-SPC; documento 22169 de la biblioteca SIGRID).
Considera lluvias como las de los veranos 1983, 1998, 2017 y 2023. Se descarga el shapefile
público del escenario (`escenario_climatico_llu/13_shape.zip`, ≈ 350 MB), que trae:
- `susc_inun` y `susc_mm`: polígonos de susceptibilidad a inundación y a movimientos en masa
  (huaicos, deslizamientos), con el nivel en `gridcode` (1 muy bajo … 5 muy alto), en UTM 18S;
- `Riesgo_Inund_Distritos` y `Riesgo_MMasa_Distritos`: una fila por distrito con las
  viviendas del Censo 2017 (`VIV_2017`) y las que están en áreas de mayor susceptibilidad
  (`viv_sinu` para inundación, `vivsm_ma_a` para movimientos en masa).

Negocios: Overture Maps (tema *places*, versión 2026-11-18.0, ya en `data/raw/`; ver
scripts/README.md). Cada negocio se asigna a su distrito con `districts.parquet`.

Método (por zona = distrito):
1. Nivel de peligro de cada negocio = el mayor de sus dos niveles (inundación, huaico).
   Solo se cargan los polígonos de nivel medio o mayor (3 a 5): el fondo de nivel 2 de
   inundación es un solo polígono de 1.3 millones de vértices que vuelve lentísimo el
   cruce. Un negocio fuera de esos polígonos cuenta como bajo (2), que es el piso de la
   capa de inundación en La Libertad (ahí no hay zonas de nivel 1).
2. Puntaje del nivel: (nivel − 1) / 4 → muy bajo 0, bajo 0.25, medio 0.5, alto 0.75,
   muy alto 1. Así "alto" queda sobre el umbral de riesgo alto de la API (0.6) y "medio"
   sobre el de riesgo medio (0.3), sin forzar ningún distrito.
3. Exposición = promedio del puntaje de los negocios del distrito, encogido hacia una
   referencia por viviendas con `PRIOR_WEIGHT` negocios ficticios:
   `(suma de puntajes + PRIOR_WEIGHT × referencia) / (negocios + PRIOR_WEIGHT)`.
   La referencia sale de la tabla distrital de CENEPRED: las viviendas en áreas de mayor
   susceptibilidad (alto o muy alto, el mayor de las dos capas) valen 0.75 y el resto 0.25
   (bajo). Así, en Trujillo (14 mil negocios en Overture) manda dónde están los negocios,
   y en un distrito de la sierra con 3 puntos manda dónde viven las personas. En ningún
   caso pesa el área del distrito.
4. `exposure_method`: `cenepred_businesses` si el distrito tiene al menos `PRIOR_WEIGHT`
   negocios (pesan más que la referencia) y `cenepred_households` si no.

Límites: el escenario es para lluvias de un Niño (no de un verano normal), así que la costa
sale alta casi entera, como en el estudio de CENEPRED. Overture no tiene todos los negocios
(sobre todo los informales y los rurales) e incluye algunos lugares que no son negocios.

La exposición describe el lugar, nunca a la persona: sirve para diseñar el crédito (plan B,
alerta de temporada), nunca para negarlo (regla 8).

Usa DuckDB con la extensión `spatial` (no hace falta el grupo `etl`).

Salida: data/processed/zone_exposure.parquet con `zone`, `exposure` (0..1),
`exposure_method`, `n_places`, `place_score`, `household_prior`, `source` y
`downloaded_on` (fecha de descarga del shapefile de CENEPRED).

Uso (desde backend/):
    uv run python scripts/cenepred.py            # descarga (≈ 350 MB) y guarda copia en data/raw/
    uv run python scripts/cenepred.py --offline  # usa la última copia de data/raw/
"""

import argparse
import logging
import shutil
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

logger = logging.getLogger("cenepred")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SIGRID_HOST = "https://sigrid.cenepred.gob.pe/"
SHAPE_URL = SIGRID_HOST + "sigridv3/storage/escenario_climatico_llu/13_shape.zip"
SOURCE = (
    "CENEPRED, SIGRID: escenario de riesgo por inundaciones y movimientos en masa ante "
    "lluvias del Fenómeno El Niño (26/06/2026), capas susc_inun y susc_mm; negocios: "
    "Overture Maps 2026-11-18.0"
)
RAW_PREFIX = "cenepred_fen_scenario_"
RAW_SUFFIX = ".shape.zip"

HAZARD_LAYERS = ("susc_inun", "susc_mm")  # inundación, movimientos en masa
DISTRICT_LAYERS = ("Riesgo_Inund_Distritos", "Riesgo_MMasa_Distritos")
HIGH_HOUSEHOLDS = ("viv_sinu", "vivsm_ma_a")  # viviendas en mayor susceptibilidad, por capa
UTM = "EPSG:32718"  # CRS de las capas de CENEPRED (UTM 18S en todo el país)

PRIOR_WEIGHT = 20  # negocios ficticios con el puntaje de la referencia por viviendas
MIN_LOADED_LEVEL = 3  # polígonos que se cruzan con los negocios
FLOOR_LEVEL = 2  # nivel de un negocio fuera de esos polígonos
HIGH_SCORE = 0.75  # puntaje de "alto": viviendas en áreas de mayor susceptibilidad
LOW_SCORE = 0.25  # puntaje de "bajo": el resto de viviendas
REGION_UBIGEO = "13"
EXPECTED_ZONES = 84
CHECK_ZONES = ("trujillo", "el_porvenir", "florencia_de_mora", "huanchaco", "la_esperanza")


def level_score(level: np.ndarray) -> np.ndarray:
    """Nivel de susceptibilidad 1..5 → puntaje 0..1 (alto = 0.75, muy alto = 1).

    Sin nivel (fuera de los polígonos cargados) cuenta como `FLOOR_LEVEL`, bajo.
    """
    values = np.nan_to_num(np.asarray(level, dtype=float), nan=FLOOR_LEVEL)
    return (np.clip(values, 1, 5) - 1) / 4


def _numbers(values: object) -> np.ndarray:
    numbers = pd.to_numeric(pd.Series(values), errors="coerce")
    return np.nan_to_num(np.asarray(numbers, dtype=float), nan=0.0)


def parse_district_households(flood: pd.DataFrame, mass_movement: pd.DataFrame) -> pd.DataFrame:
    """Viviendas en áreas de mayor susceptibilidad por distrito (tablas de CENEPRED).

    Devuelve `ubigeo`, `households` y `high_share` (0..1): la mayor de las dos
    proporciones, inundación o movimientos en masa.
    """
    shares: list[pd.DataFrame] = []
    for table, high in zip((flood, mass_movement), HIGH_HOUSEHOLDS, strict=True):
        missing = {"UBIGEO", "VIV_2017", high} - set(table.columns)
        if missing:
            raise ValueError(f"Faltan columnas en la tabla distrital de CENEPRED: {missing}")
        ubigeo = [str(u).zfill(6) for u in table["UBIGEO"]]
        if not all(u.isdigit() and len(u) == 6 for u in ubigeo):
            raise ValueError("Hay UBIGEO inválidos en la tabla distrital de CENEPRED")
        if len(set(ubigeo)) != len(ubigeo):
            raise ValueError("UBIGEO repetidos en la tabla distrital de CENEPRED")
        total, exposed = _numbers(table["VIV_2017"]), _numbers(table[high])
        share = np.divide(exposed, total, out=np.zeros_like(total), where=total > 0)
        shares.append(
            pd.DataFrame({"ubigeo": ubigeo, "households": total, high: np.clip(share, 0, 1)})
        )
    merged = shares[0].merge(shares[1].drop(columns="households"), on="ubigeo", how="outer")
    high_share = np.nan_to_num(merged[list(HIGH_HOUSEHOLDS)].to_numpy(dtype=float)).max(axis=1)
    return pd.DataFrame(
        {
            "ubigeo": merged["ubigeo"].to_numpy(),
            "households": np.nan_to_num(merged["households"].to_numpy(dtype=float)),
            "high_share": high_share,
        }
    )


def household_prior(high_share: np.ndarray) -> np.ndarray:
    """Puntaje de referencia: viviendas en mayor susceptibilidad = alto; el resto = bajo."""
    return LOW_SCORE + (HIGH_SCORE - LOW_SCORE) * np.clip(np.asarray(high_share, float), 0, 1)


def exposure_by_zone(
    places: pd.DataFrame, prior: pd.DataFrame, prior_weight: float = PRIOR_WEIGHT
) -> pd.DataFrame:
    """Exposición por zona ponderada por negocios y encogida hacia la referencia.

    `places`: una fila por negocio con `zone`, `flood_level` y `mass_movement_level`.
    `prior`: una fila por zona con `zone` y `household_prior` (0..1); define las zonas
    de la salida, aunque no tengan negocios.
    """
    zones = [str(z) for z in prior["zone"]]
    if len(set(zones)) != len(zones):
        raise ValueError("Zonas repetidas en la referencia por viviendas")
    unknown = {str(z) for z in places["zone"]} - set(zones)
    if unknown:
        raise ValueError(f"Negocios en zonas fuera del catálogo: {sorted(unknown)}")
    levels = places[["flood_level", "mass_movement_level"]].to_numpy(dtype=float)
    # El peor de los dos peligros (fmax ignora el NaN de una capa sin polígono).
    worst = np.fmax(levels[:, 0], levels[:, 1])
    scores = level_score(worst)
    position = {zone: i for i, zone in enumerate(zones)}
    index = np.array([position[str(z)] for z in places["zone"]], dtype=int)
    n_places = np.bincount(index, minlength=len(zones))
    score_sum = np.bincount(index, weights=scores, minlength=len(zones))
    prior_score = prior["household_prior"].to_numpy(dtype=float)
    place_score = np.divide(
        score_sum, n_places, out=np.full(len(zones), np.nan), where=n_places > 0
    )
    exposure = np.clip((score_sum + prior_weight * prior_score) / (n_places + prior_weight), 0, 1)
    method = np.where(n_places >= prior_weight, "cenepred_businesses", "cenepred_households")
    return pd.DataFrame(
        {
            "zone": zones,
            "exposure": exposure,
            "exposure_method": method,
            "n_places": n_places,
            "place_score": place_score,
            "household_prior": prior_score,
        }
    )


def validate_exposure(table: pd.DataFrame, expected: int = EXPECTED_ZONES) -> None:
    """Una fila por zona, sin vacíos y con la exposición entre 0 y 1."""
    zones = table["zone"].tolist()
    if len(zones) != expected or len(set(zones)) != len(zones):
        raise ValueError(f"Se esperaban {expected} zonas únicas y salieron {len(zones)}")
    exposure = table["exposure"].to_numpy(dtype=float)
    if np.isnan(exposure).any() or (exposure < 0).any() or (exposure > 1).any():
        raise ValueError("Hay exposiciones vacías o fuera de 0..1")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;").fetchall()
    return con


def _layer(shape_zip: Path, name: str) -> str:
    return f"/vsizip/{shape_zip}/Shape/{name}.shp"


def read_district_tables(
    con: duckdb.DuckDBPyConnection, shape_zip: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tablas distritales de CENEPRED (inundación, movimientos en masa) de La Libertad."""
    flood, mass_movement = (
        con.execute(
            "select * exclude (geom) from ST_Read(?) where UBIGEO like ?",
            [_layer(shape_zip, name), f"{REGION_UBIGEO}%"],
        ).df()
        for name in DISTRICT_LAYERS
    )
    return flood, mass_movement


def read_place_levels(
    con: duckdb.DuckDBPyConnection, shape_zip: Path, places_parquet: Path, districts: Path
) -> pd.DataFrame:
    """Cada negocio de Overture en La Libertad con su zona y sus dos niveles de peligro."""
    con.execute(
        """
        create or replace table zone_shapes as
        select id as zone, ST_Transform(geometry::geometry, 'EPSG:4326', ?, always_xy := true) as g,
               geometry::geometry as g4326
        from read_parquet(?)
        """,
        [UTM, str(districts)],
    ).fetchall()
    env = con.execute("select ST_Extent(ST_Union_Agg(g)) from zone_shapes").fetchone()
    if env is None:
        raise ValueError("No se pudo calcular el recuadro de los distritos")
    box = env[0]
    bounds = [box["min_x"], box["max_x"], box["min_y"], box["max_y"]]
    for name in HAZARD_LAYERS:
        con.execute(
            f"""
            create or replace table {name} as
            select gridcode::integer as level, geom
            from ST_Read(?)
            where gridcode >= ?
              and ST_XMax(geom) >= ? and ST_XMin(geom) <= ?
              and ST_YMax(geom) >= ? and ST_YMin(geom) <= ?
            """,  # noqa: S608  # el nombre de la tabla viene de HAZARD_LAYERS, fijo
            [_layer(shape_zip, name), MIN_LOADED_LEVEL, *bounds],
        ).fetchall()
    con.execute(
        """
        create or replace table places as
        select p.id, z.zone,
               ST_Transform(p.geometry::geometry, 'EPSG:4326', ?, always_xy := true) as g
        from read_parquet(?) p
        join zone_shapes z on ST_Contains(z.g4326, p.geometry::geometry)
        where p.bbox.xmin between -80 and -76.5 and p.bbox.ymin between -9.6 and -6.8
        """,
        [UTM, str(places_parquet)],
    ).fetchall()
    return con.execute(
        """
        with flood as (
            select p.id, max(s.level) as level
            from places p join susc_inun s on ST_Intersects(s.geom, p.g)
            group by p.id
        ),
        mass_movement as (
            select p.id, max(s.level) as level
            from places p join susc_mm s on ST_Intersects(s.geom, p.g)
            group by p.id
        )
        select p.id, p.zone, f.level as flood_level, m.level as mass_movement_level
        from places p
        left join flood f using (id)
        left join mass_movement m using (id)
        """
    ).df()


def _download(url: str, dest: Path) -> None:
    if not url.startswith(SIGRID_HOST):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:  # noqa: S310  (dominio comprobado)
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)
    logger.info("Descargado %s (%d MB)", dest.name, dest.stat().st_size >> 20)


def _latest_raw(pattern: str) -> Path:
    files = sorted((DATA_DIR / "raw").glob(pattern))
    if not files:
        raise SystemExit(f"No hay {pattern} en data/raw/: corre el script sin --offline")
    return files[-1]


def _shape_zip(offline: bool) -> tuple[Path, date]:
    if offline:
        path = _latest_raw(f"{RAW_PREFIX}*{RAW_SUFFIX}")
        return path, date.fromisoformat(path.name.removeprefix(RAW_PREFIX).removesuffix(RAW_SUFFIX))
    downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
    path = DATA_DIR / "raw" / f"{RAW_PREFIX}{downloaded_on.isoformat()}{RAW_SUFFIX}"
    logger.info("Descargando el escenario de CENEPRED (≈ 350 MB)")
    _download(SHAPE_URL, path)
    return path, downloaded_on


def main() -> None:
    parser = argparse.ArgumentParser(description="Exposición por zona (CENEPRED + Overture)")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    shape_zip, downloaded_on = _shape_zip(args.offline)
    districts = DATA_DIR / "processed" / "districts.parquet"
    zones = pd.read_parquet(districts, columns=["id", "ubigeo"]).rename(columns={"id": "zone"})

    con = _connect()
    households = parse_district_households(*read_district_tables(con, shape_zip))
    prior = zones.merge(households, on="ubigeo", how="left")
    missing = prior.loc[prior["high_share"].isna(), "zone"].tolist()
    if missing:
        raise ValueError(f"Distritos sin fila en la tabla de CENEPRED: {missing}")
    prior["household_prior"] = household_prior(prior["high_share"].to_numpy(dtype=float))

    places = read_place_levels(
        con, shape_zip, _latest_raw("overture_places_peru_*.parquet"), districts
    )
    table = exposure_by_zone(places, prior)
    validate_exposure(table)
    table["source"] = SOURCE
    table["downloaded_on"] = downloaded_on

    out = DATA_DIR / "processed" / "zone_exposure.parquet"
    table.to_parquet(out, index=False)
    logger.info("%d zonas, %d negocios ubicados → %s", len(table), len(places), out.name)
    by_method = table["exposure_method"].value_counts().to_dict()
    logger.info("Método: %s", by_method)
    for zone in CHECK_ZONES:
        row = table.loc[table["zone"] == zone].iloc[0]
        logger.info("  %-18s %.2f (%d negocios)", zone, row["exposure"], row["n_places"])


if __name__ == "__main__":
    main()
