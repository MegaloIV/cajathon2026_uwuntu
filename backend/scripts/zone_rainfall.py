"""ETL de lluvia mensual por zona: climatología 1991-2020 y años análogos 1998, 2017 y 2023.

Fuente: CHIRPS v3.0 (Climate Hazards Center, UC Santa Barbara), lluvia mensual en mm a
0.05° (≈ 5.5 km) desde 1981, que combina satélite y estaciones. Es pública por HTTPS, sin
clave ni registro (`data.chc.ucsb.edu`). La fuente prevista, SENAMHI PISCO, solo está en el
IRI Data Library, que ahora pide iniciar sesión, y su versión estable termina en 2016 (no
trae 2017 ni 2023). Ver docs/backend/fuentes-datos-etl.md, 2.5.

Descarga: solo el recuadro de La Libertad (`LON_MIN`..`LAT_MAX`) y los meses de enero de
1991 a abril de 2023, leídos por rangos de bytes del NetCDF mundial (8 GB) con netCDF4
(grupo `etl`; se carga con importlib porque en CI no se instala). Baja unos 40 bloques
comprimidos (≈ 3 minutos). El recorte se guarda en data/raw/ como `.npz` de NumPy, así el
modo `--offline` y los tests no necesitan el grupo `etl`.

Método (por zona = distrito de `districts.parquet`):
1. Píxeles de la zona: los de tierra cuyo centro cae dentro del polígono (DuckDB spatial).
   Si ninguno cae dentro (distritos más chicos que un píxel, como Florencia de Mora), el
   píxel de tierra más cercano al punto del distrito (`lon`, `lat`, dentro del polígono).
2. Lluvia de la zona en cada mes = promedio simple de sus píxeles.
3. Climatología = promedio de 1991 a 2020 de cada mes (la normal climática de la OMM).
4. Años análogos (enero a abril de 1998, 2017 y 2023, el verano del Niño): lluvia del mes y
   `ratio_to_climatology` = lluvia ÷ climatología de ese mes en esa zona. En la costa
   desértica la climatología de algunos meses es casi cero; para que el cociente no se
   dispare, el divisor tiene un piso de `MIN_CLIMATOLOGY_MM`.
5. El escenario de cada año sale de `icen_summers.parquet` (scripts/icen.py): 1998
   `extreme_nino`, 2017 `heavy_rains`, 2023 `strong_nino`.

Límites: en la costa desértica CHIRPS tiene un piso de ruido de 3 a 8 mm en todos los meses
(45 a 155 mm al año, cuando las estaciones registran unos pocos). Eso infla la climatología,
así que los cocientes de la costa quedan por debajo de lo que de verdad llovió de más, y
2017 casi no se ve en Trujillo. Por eso zone_monthly_risk.py da a la costa árida la forma
de la temporada de la sierra vecina.

Salidas en data/processed/:
- `zone_rainfall_climatology.parquet`: `zone`, `month` (1..12), `mm`, `n_pixels`,
  `pixel_method` (`polygon` o `point`), `source`, `downloaded_on`.
- `zone_rainfall_analogs.parquet`: `zone`, `year`, `month` (1..4), `mm`, `climatology_mm`,
  `ratio_to_climatology`, `scenario`, `source`, `downloaded_on`.

`scripts/zone_monthly_risk.py` toma de la climatología la forma de la temporada de lluvias.

Uso (desde backend/, después de scripts/districts.py y scripts/icen.py):
    uv run --group etl python scripts/zone_rainfall.py   # descarga el recorte (≈ 3 min)
    uv run python scripts/zone_rainfall.py --offline     # usa la última copia de data/raw/
"""

import argparse
import importlib
import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

logger = logging.getLogger("zone_rainfall")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CHC_HOST = "https://data.chc.ucsb.edu/"
NETCDF_URL = CHC_HOST + "products/CHIRPS/v3.0/monthly/global/netcdf/chirps-v3.0.monthly.nc"
SOURCE = (
    "CHIRPS v3.0 (Climate Hazards Center, UCSB), lluvia mensual a 0.05°; promedio sobre los "
    "píxeles del distrito (districts.parquet)"
)
RAW_PREFIX = "chirps_v3_monthly_la_libertad_"

# Recuadro de La Libertad (-79.69..-76.90, -8.97..-6.94) con un margen de dos píxeles.
LON_MIN, LON_MAX = -79.8, -76.8
LAT_MIN, LAT_MAX = -9.1, -6.8
CLIMATOLOGY_YEARS = (1991, 2020)
ANALOG_YEARS = (1998, 2017, 2023)
ANALOG_MONTHS = (1, 2, 3, 4)  # el verano del Niño en la costa norte
MIN_CLIMATOLOGY_MM = 1.0  # piso del divisor del cociente (costa desértica)
EXPECTED_ZONES = 84
CHECK_ZONES = ("trujillo", "el_porvenir", "huanchaco", "chocope", "huamachuco")


def crop_slice(axis: np.ndarray, low: float, high: float) -> slice:
    """Índices de un eje creciente (centros de píxel) entre `low` y `high`."""
    values = np.asarray(axis, dtype=float)
    if (np.diff(values) <= 0).any():
        raise ValueError("El eje de la grilla no es creciente")
    start, stop = np.searchsorted(values, [low, high])
    if stop <= start:
        raise ValueError(f"El recuadro {low}..{high} no cae en la grilla")
    return slice(int(start), int(stop))


def decode_months(days: np.ndarray, units: str) -> tuple[np.ndarray, np.ndarray]:
    """Eje de tiempo de CHIRPS (`days since AAAA-M-D`) → años y meses."""
    found = re.match(r"days since (\d{4})-(\d{1,2})-(\d{1,2})", units)
    if not found:
        raise ValueError(f"Unidades de tiempo inesperadas: {units!r}")
    base = date(*(int(g) for g in found.groups()))
    dates = [base + timedelta(days=float(d)) for d in np.asarray(days, dtype=float)]
    return np.array([d.year for d in dates]), np.array([d.month for d in dates])


def time_slice(years: np.ndarray, months: np.ndarray) -> slice:
    """Meses que hacen falta: de enero del primer año de la climatología al último análogo."""
    stamp = np.asarray(years) * 12 + np.asarray(months) - 1
    first = CLIMATOLOGY_YEARS[0] * 12
    last = max(CLIMATOLOGY_YEARS[1] * 12 + 11, max(ANALOG_YEARS) * 12 + max(ANALOG_MONTHS) - 1)
    inside = np.flatnonzero((stamp >= first) & (stamp <= last))
    if len(inside) != last - first + 1:
        raise ValueError("Faltan meses en CHIRPS para la climatología o los años análogos")
    return slice(int(inside[0]), int(inside[-1]) + 1)


def land_mask(precip: np.ndarray) -> np.ndarray:
    """Píxeles con dato en todos los meses (el mar y los bordes quedan fuera)."""
    return np.isfinite(precip).all(axis=0)


def pixel_centers(lat: np.ndarray, lon: np.ndarray, land: np.ndarray) -> pd.DataFrame:
    """Centros de los píxeles de tierra: `row`, `col`, `lon`, `lat`."""
    rows, cols = np.nonzero(land)
    return pd.DataFrame(
        {"row": rows, "col": cols, "lon": np.asarray(lon)[cols], "lat": np.asarray(lat)[rows]}
    )


def assign_pixels(
    inside: pd.DataFrame,
    points: pd.DataFrame,
    lat: np.ndarray,
    lon: np.ndarray,
    land: np.ndarray,
) -> pd.DataFrame:
    """Píxeles de cada zona: los de dentro del polígono o, si no hay, el más cercano al punto.

    `inside` trae `zone`, `row`, `col` (centros dentro del polígono); `points`, `zone`, `lon`,
    `lat` (el punto del distrito). Devuelve `zone`, `row`, `col`, `pixel_method`.
    """
    centers = pixel_centers(lat, lon, land)
    if centers.empty:
        raise ValueError("No hay píxeles de tierra en el recorte")
    parts = [
        pd.DataFrame(
            {
                "zone": inside["zone"].to_numpy(),
                "row": inside["row"].to_numpy(dtype=int),
                "col": inside["col"].to_numpy(dtype=int),
                "pixel_method": "polygon",
            }
        )
    ]
    missing = ~np.isin(points["zone"].to_numpy(), inside["zone"].to_numpy())
    if missing.any():
        px = points["lon"].to_numpy(dtype=float)[missing]
        py = points["lat"].to_numpy(dtype=float)[missing]
        # Distancia en grados, con la longitud corregida por la latitud.
        dx = (px[:, None] - centers["lon"].to_numpy()[None, :]) * np.cos(np.radians(py))[:, None]
        dy = py[:, None] - centers["lat"].to_numpy()[None, :]
        best = np.hypot(dx, dy).argmin(axis=1)
        parts.append(
            pd.DataFrame(
                {
                    "zone": points["zone"].to_numpy()[missing],
                    "row": centers["row"].to_numpy()[best],
                    "col": centers["col"].to_numpy()[best],
                    "pixel_method": "point",
                }
            )
        )
    table = pd.concat(parts, ignore_index=True)
    unknown = set(table["zone"]) - set(points["zone"])
    if unknown:
        raise ValueError(f"Píxeles de zonas que no están en el catálogo: {sorted(unknown)}")
    return table.sort_values(["zone", "row", "col"], ignore_index=True)


def zone_series(
    precip: np.ndarray, years: np.ndarray, months: np.ndarray, pixels: pd.DataFrame
) -> pd.DataFrame:
    """Lluvia mensual de cada zona = promedio de sus píxeles: `zone`, `year`, `month`, `mm`."""
    frames = []
    for zone, group in pixels.groupby("zone", sort=True):
        values = precip[:, group["row"].to_numpy(), group["col"].to_numpy()]
        if not np.isfinite(values).all():
            raise ValueError(f"La zona {zone} tiene píxeles sin dato")
        frames.append(
            pd.DataFrame({"zone": zone, "year": years, "month": months, "mm": values.mean(axis=1)})
        )
    return pd.concat(frames, ignore_index=True)


def _long(grid: pd.DataFrame, value: str) -> pd.DataFrame:
    """Tabla zona × mes (12 columnas) → filas `zone`, `month`, `value`."""
    names = [str(z) for z in grid.index]
    return pd.DataFrame(
        {
            "zone": np.repeat(names, 12),
            "month": np.tile(np.arange(1, 13), len(names)),
            value: grid.to_numpy(dtype=float).ravel(),
        }
    )


def climatology(series: pd.DataFrame, years: tuple[int, int] = CLIMATOLOGY_YEARS) -> pd.DataFrame:
    """Promedio por zona y mes en los años de la normal: `zone`, `month`, `mm`."""
    first, last = years
    year = series["year"].to_numpy(dtype=int)
    period = series.loc[(year >= first) & (year <= last)]
    counts = period.pivot_table(index="zone", columns="month", values="year", aggfunc="nunique")
    complete = [int(m) for m in counts.columns] == list(range(1, 13)) and bool(
        (counts.to_numpy() == last - first + 1).all()
    )
    if counts.empty or not complete:
        raise ValueError(f"La climatología necesita los 12 meses de {first} a {last} por zona")
    grid = period.pivot_table(index="zone", columns="month", values="mm", aggfunc="mean")
    return _long(grid, "mm")


def analog_anomalies(
    series: pd.DataFrame,
    normal: pd.DataFrame,
    scenarios: Mapping[int, str],
    years: Sequence[int] = ANALOG_YEARS,
    months: Sequence[int] = ANALOG_MONTHS,
) -> pd.DataFrame:
    """Lluvia de los años análogos y su cociente sobre la climatología de cada zona y mes."""
    missing = [y for y in years if y not in scenarios]
    if missing:
        raise ValueError(f"Años análogos sin escenario del ICEN: {missing}")
    chosen = series[series["year"].isin(years) & series["month"].isin(months)]
    table = chosen.merge(
        normal.rename(columns={"mm": "climatology_mm"}), on=["zone", "month"], how="left"
    )
    if len(table) != len(set(series["zone"])) * len(years) * len(months):
        raise ValueError("Faltan meses de los años análogos")
    if np.isnan(table["climatology_mm"].to_numpy(dtype=float)).any():
        raise ValueError("Hay meses análogos sin climatología")
    divisor = np.maximum(table["climatology_mm"].to_numpy(float), MIN_CLIMATOLOGY_MM)
    table["ratio_to_climatology"] = table["mm"].to_numpy(float) / divisor
    table["scenario"] = [scenarios[int(y)] for y in table["year"]]
    return table.sort_values(["zone", "year", "month"], ignore_index=True).reindex(
        columns=[
            "zone",
            "year",
            "month",
            "mm",
            "climatology_mm",
            "ratio_to_climatology",
            "scenario",
        ]
    )


def validate_climatology(table: pd.DataFrame, zones: set[str]) -> None:
    """Doce meses por zona del catálogo y lluvias no negativas."""
    if set(table["zone"]) != zones or len(table) != 12 * len(zones):
        raise ValueError("Cada zona del catálogo debe tener exactamente 12 meses")
    mm = table["mm"].to_numpy(float)
    if np.isnan(mm).any() or (mm < 0).any():
        raise ValueError("Hay lluvias vacías o negativas en la climatología")


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;").fetchall()
    return con


def pixels_inside(
    con: duckdb.DuckDBPyConnection, districts: Path, centers: pd.DataFrame
) -> pd.DataFrame:
    """Píxeles cuyo centro cae dentro de cada distrito: `zone`, `row`, `col`."""
    con.register("pixel_centers", centers)
    return con.execute(
        """
        select d.id as zone, p.row, p.col
        from read_parquet(?) d
        join pixel_centers p on ST_Contains(d.geometry::geometry, ST_Point(p.lon, p.lat))
        """,
        [str(districts)],
    ).df()


def read_netcdf_crop(
    url: str, pick_times: Callable[[np.ndarray, np.ndarray], slice]
) -> dict[str, np.ndarray]:
    """Recorte de La Libertad de un NetCDF de CHIRPS, leído por rangos de bytes.

    `pick_times` recibe los años y meses del archivo y devuelve los índices de tiempo a leer.
    """
    if not url.startswith(CHC_HOST):
        raise ValueError(f"URL inesperada: {url}")
    netcdf = importlib.import_module("netCDF4")  # grupo etl: en CI no se instala
    for attempt in range(3):
        try:
            with netcdf.Dataset(url + "#mode=bytes") as ds:
                lat, lon = ds["latitude"][:].filled(np.nan), ds["longitude"][:].filled(np.nan)
                years, months = decode_months(ds["time"][:].filled(np.nan), ds["time"].units)
                rows, cols = crop_slice(lat, LAT_MIN, LAT_MAX), crop_slice(lon, LON_MIN, LON_MAX)
                times = pick_times(years, months)
                logger.info(
                    "Leyendo %d meses × %d × %d píxeles de CHIRPS",
                    times.stop - times.start,
                    rows.stop - rows.start,
                    cols.stop - cols.start,
                )
                precip = ds["precip"][times, rows, cols].astype("float32").filled(np.nan)
            return {
                "precip": precip,
                "lat": lat[rows],
                "lon": lon[cols],
                "year": years[times],
                "month": months[times],
            }
        except (OSError, RuntimeError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("inalcanzable")


def _read_remote_crop() -> dict[str, np.ndarray]:
    """Recorte de La Libertad del NetCDF mundial de CHIRPS (1991 a los años análogos)."""
    return read_netcdf_crop(NETCDF_URL, time_slice)


def zone_pixels(
    districts: Path, lat: np.ndarray, lon: np.ndarray, land: np.ndarray
) -> pd.DataFrame:
    """Píxeles de cada zona del catálogo: `zone`, `row`, `col`, `pixel_method`."""
    con = _connect()
    inside = pixels_inside(con, districts, pixel_centers(lat, lon, land))
    points = pd.read_parquet(districts, columns=["id", "lon", "lat"]).rename(columns={"id": "zone"})
    if len(points) != EXPECTED_ZONES:
        raise ValueError(f"Se esperaban {EXPECTED_ZONES} zonas y hay {len(points)}")
    return assign_pixels(inside, points, lat, lon, land)


def _crop(offline: bool) -> tuple[dict[str, np.ndarray], date]:
    raw = DATA_DIR / "raw"
    if offline:
        files = sorted(raw.glob(f"{RAW_PREFIX}*.npz"))
        if not files:
            raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
        downloaded_on = date.fromisoformat(files[-1].stem.removeprefix(RAW_PREFIX))
        with np.load(files[-1], allow_pickle=False) as saved:
            return {name: saved[name] for name in saved.files}, downloaded_on
    downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
    logger.info("Descargando el recorte de La Libertad de CHIRPS v3.0 (≈ 3 min)")
    crop = _read_remote_crop()
    np.savez_compressed(
        raw / f"{RAW_PREFIX}{downloaded_on.isoformat()}.npz",
        precip=crop["precip"],
        lat=crop["lat"],
        lon=crop["lon"],
        year=crop["year"],
        month=crop["month"],
    )
    return crop, downloaded_on


def _scenarios(processed: Path) -> dict[int, str]:
    path = processed / "icen_summers.parquet"
    if not path.is_file():
        raise SystemExit("Falta icen_summers.parquet: corre antes scripts/icen.py")
    summers = pd.read_parquet(path, columns=["summer", "scenario"])
    return {int(y): str(s) for y, s in zip(summers["summer"], summers["scenario"], strict=True)}


def _log_summary(normal: pd.DataFrame, analogs: pd.DataFrame) -> None:
    for zone in CHECK_ZONES:
        clim = normal.loc[normal["zone"] == zone, "mm"].round(1).tolist()
        logger.info("Climatología de %s (ene..dic, mm): %s", zone, clim)
        for year in ANALOG_YEARS:
            rows = analogs[(analogs["zone"] == zone) & (analogs["year"] == year)]
            ratios = rows["ratio_to_climatology"].round(1).tolist()
            logger.info("  %d (ene..abr) × climatología: %s", year, ratios)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lluvia mensual por zona (CHIRPS v3.0)")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    processed = DATA_DIR / "processed"
    districts = processed / "districts.parquet"
    if not districts.is_file():
        raise SystemExit("Falta districts.parquet: corre antes scripts/districts.py")
    scenarios = _scenarios(processed)
    crop, downloaded_on = _crop(args.offline)
    precip = np.asarray(crop["precip"], dtype=float)
    lat, lon = np.asarray(crop["lat"], float), np.asarray(crop["lon"], float)
    land = land_mask(precip)

    pixels = zone_pixels(districts, lat, lon, land)
    series = zone_series(precip, crop["year"], crop["month"], pixels)

    normal = climatology(series)
    validate_climatology(normal, set(pixels["zone"]))
    analogs = analog_anomalies(series, normal, scenarios)
    analogs = analogs.assign(source=SOURCE, downloaded_on=downloaded_on)
    method = pixels.groupby("zone", as_index=False).agg(
        n_pixels=("row", "size"), pixel_method=("pixel_method", "first")
    )
    normal = normal.merge(method, on="zone").assign(source=SOURCE, downloaded_on=downloaded_on)

    normal.to_parquet(processed / "zone_rainfall_climatology.parquet", index=False)
    analogs.to_parquet(processed / "zone_rainfall_analogs.parquet", index=False)
    by_point = int(np.sum(method["pixel_method"].to_numpy() == "point"))
    logger.info(
        "%d zonas (%d con el píxel del punto) → zone_rainfall_climatology y zone_rainfall_analogs",
        len(method),
        by_point,
    )
    _log_summary(normal, analogs)


if __name__ == "__main__":
    main()
