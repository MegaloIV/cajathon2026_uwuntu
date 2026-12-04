"""ETL de la lluvia de la temporada en curso por zona, con CHIRPS v3.0 final y preliminar.

Complementa a `scripts/zone_rainfall.py` (climatología 1991-2020 y años análogos): lee la
temporada de lluvias que corre ahora (de noviembre a abril) y la compara con lo normal. Con eso
la API puede decir si ya hay "impacto confirmado por lluvia" en una zona, la propuesta de
docs/backend/fuentes-datos-etl.md, 2.5. Es solo una señal informativa: el motor no la usa.

Qué publica el Climate Hazards Center (verificado en data.chc.ucsb.edu el 04/12/2026):
- CHIRPS v3.0 final mensual en NetCDF por año (`monthly/global/netcdf/by_year/`): 12 meses a
  0.05°, el mismo producto que la climatología. Se actualiza hacia la tercera semana del mes
  siguiente (hoy llega a octubre de 2026). Es la fuente preferida.
- CHIRPS v3.0 preliminar mensual en GeoTIFF global (`prelim/monthly/global/tifs/`, 7200 × 2400
  píxeles de 0.05°, `-9999` sin dato): sale el día 2 del mes siguiente. Cubre los meses que el
  final todavía no trae. También hay péntadas (`prelim/pentads/`, 6 por mes, 2 días después de
  cada una) y décadas; no se usan: un mes a medias no se puede comparar con la climatología.
  El preliminar no pasa el mismo control de calidad que el final y puede cambiar un poco
  cuando sale el final.

Método (igual que zone_rainfall.py, con sus mismas funciones y el mismo piso de 1 mm):
1. Meses de la temporada: de noviembre hasta el último mes completo, sin pasar de abril. Cada
   mes sale del final si ya está y, si no, del preliminar.
2. Lluvia de la zona = promedio de sus píxeles; cociente = lluvia ÷ climatología del mes.
3. `season_ratio_to_date` = lluvia acumulada desde noviembre ÷ climatología acumulada.
4. `cumulative_ratio` = lo mismo desde enero (nulo en noviembre y diciembre). Es la medida de
   la propuesta: un solo mes es muy ruidoso y enero solo da falsas alarmas.
5. `confirmed` = al cierre de febrero, marzo o abril, `cumulative_ratio` ≥ `threshold`: 2.0
   en la costa árida (menos de `ARID_ANNUAL_MM` al año en CHIRPS) y 1.75 en el resto, los
   umbrales calibrados con los veranos de 1991 a 2020.

Límites: en la costa desértica CHIRPS tiene un piso de ruido que infla la climatología, así que
los cocientes de la costa quedan por debajo de lo que llovió de verdad (úsense como señal
relativa). No ve bien 2017 en Trujillo. Fuera de la temporada de confirmación (noviembre a
enero) no hay umbral que aplicar: la tabla solo trae las cifras.

Salida en data/processed/ (y su copia en data/fallback/ con scripts/export_fallback.py):
- `zone_rainfall_current.parquet`: `zone`, `season` (`2026-2027`), `year`, `month`,
  `rain_mm`, `climatology_mm`, `ratio_to_climatology`, `season_ratio_to_date`,
  `cumulative_ratio`, `arid_coast`, `threshold`, `confirmed`, `product` (`final` o
  `preliminary`), `source`, `downloaded_on`.

Uso (desde backend/, después de scripts/districts.py y scripts/zone_rainfall.py):
    uv run --group etl python -m scripts.zone_rainfall_current   # el mes siguiente al cierre
    uv run python -m scripts.zone_rainfall_current --offline     # usa la última copia de data/raw/
    uv run --group etl python -m scripts.zone_rainfall_current --season-start 2025  # otra temporada
Correrlo una vez al mes (a partir del día 3, cuando sale el preliminar) y volver a copiar el
respaldo con scripts/export_fallback.py.
"""

import argparse
import importlib
import io
import logging
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from scripts.zone_monthly_risk import ARID_ANNUAL_MM
from scripts.zone_rainfall import (
    CHC_HOST,
    LAT_MAX,
    LAT_MIN,
    LON_MAX,
    LON_MIN,
    MIN_CLIMATOLOGY_MM,
    crop_slice,
    land_mask,
    read_netcdf_crop,
    zone_pixels,
    zone_series,
)

logger = logging.getLogger("zone_rainfall_current")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CHIRPS = CHC_HOST + "products/CHIRPS/v3.0/"
FINAL_URL = CHIRPS + "monthly/global/netcdf/by_year/chirps-v3.0.{year}.monthly.nc"
PRELIM_URL = CHIRPS + "prelim/monthly/global/tifs/chirps-v3.0.{year}.{month:02d}.tif"
RAW_PREFIX = "chirps_v3_current_la_libertad_"
SOURCE = (
    "CHIRPS v3.0 (Climate Hazards Center, UCSB), lluvia mensual a 0.05°: final si ya salió y, "
    "si no, preliminar; promedio sobre los píxeles del distrito (districts.parquet)"
)
FINAL: Final = "final"
PRELIMINARY: Final = "preliminary"

SEASON_FIRST_MONTH = 11  # la temporada va de noviembre
SEASON_LAST_MONTH = 4  # a abril
CONFIRM_MONTHS = (2, 3, 4)  # cierres en los que se mide la confirmación
ARID_THRESHOLD = 2.0  # veces la climatología desde enero, costa árida
WET_THRESHOLD = 1.75  # veces la climatología desde enero, el resto
# Grilla global del preliminar: esquina noroeste y tamaño del píxel.
GLOBAL_WEST, GLOBAL_NORTH, GLOBAL_STEP = -180.0, 60.0, 0.05
NO_DATA = -9999.0
ALIGNMENT_TOLERANCE = 1e-3  # grados: las grillas del final y del preliminar deben coincidir

Month = tuple[int, int]  # (año, mes)


class NoMonthsError(ValueError):
    """El archivo no trae ningún mes de la temporada."""


def season_months(today: date, start_year: int | None = None) -> tuple[int, list[Month]]:
    """Año de inicio de la temporada y sus meses: de noviembre al último mes completo.

    Sin `start_year`, es la temporada que corre en el último mes completo (en diciembre de
    2026, la que empezó en noviembre de 2026). Nunca pasa de abril.
    """
    reference = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    if start_year is None:
        start_year = reference[0] if reference[1] >= SEASON_FIRST_MONTH else reference[0] - 1
    first = (start_year, SEASON_FIRST_MONTH)
    last = min(reference, (start_year + 1, SEASON_LAST_MONTH))
    months = [(start_year, m) for m in range(SEASON_FIRST_MONTH, 13) if (start_year, m) <= last] + [
        (start_year + 1, m) for m in range(1, SEASON_LAST_MONTH + 1) if (start_year + 1, m) <= last
    ]
    if not months or months[0] != first:
        raise ValueError(f"La temporada que empieza en {start_year} todavía no tiene meses")
    return start_year, months


def season_label(start_year: int) -> str:
    """`2026-2027` para la temporada que empieza en noviembre de 2026."""
    return f"{start_year}-{start_year + 1}"


def window_slice(years: np.ndarray, months: np.ndarray, wanted: Sequence[Month]) -> slice:
    """Índices contiguos del eje de tiempo que caen en `wanted`; `NoMonthsError` si no hay."""
    keep = {y * 12 + m - 1 for y, m in wanted}
    stamp = np.asarray(years) * 12 + np.asarray(months) - 1
    inside = np.flatnonzero(np.isin(stamp, list(keep)))
    if len(inside) == 0:
        raise NoMonthsError("El archivo no trae meses de la temporada")
    if len(inside) != inside[-1] - inside[0] + 1:
        raise ValueError("Los meses de la temporada no son contiguos en el archivo")
    return slice(int(inside[0]), int(inside[-1]) + 1)


def crop_north_up_grid(
    data: np.ndarray, west: float, north: float, step: float, no_data: float = NO_DATA
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Recorta una grilla con el norte arriba al recuadro de La Libertad.

    Devuelve la lluvia con la latitud creciente (como el NetCDF), `lat` y `lon` de los
    centros de píxel; `no_data` pasa a NaN. `west` y `north` son la esquina del primer píxel.
    """
    values = np.asarray(data, dtype=float)
    if values.ndim != 2:
        raise ValueError("La grilla debe tener dos dimensiones")
    lon = west + step * (np.arange(values.shape[1]) + 0.5)
    lat = north - step * (np.arange(values.shape[0]) + 0.5)
    rows = crop_slice(lat[::-1], LAT_MIN, LAT_MAX)
    cols = crop_slice(lon, LON_MIN, LON_MAX)
    flipped = values[::-1]  # latitud creciente
    cropped = flipped[rows, cols].astype("float32")
    cropped[cropped == no_data] = np.nan
    return cropped, lat[::-1][rows], lon[cols]


def stack_months(
    grids: Sequence[tuple[Month, str, np.ndarray]], lat: np.ndarray, lon: np.ndarray
) -> dict[str, np.ndarray]:
    """Junta los meses (año-mes, producto, lluvia) ordenados en un solo recorte."""
    if not grids:
        raise ValueError("No hay ningún mes de la temporada")
    ordered = sorted(grids, key=lambda g: g[0])
    shape = (len(lat), len(lon))
    if any(g[2].shape != shape for g in ordered):
        raise ValueError("Los meses no tienen la misma grilla")
    months = [g[0] for g in ordered]
    if len(set(months)) != len(months):
        raise ValueError("Hay meses repetidos")
    return {
        "precip": np.stack([g[2] for g in ordered]).astype("float32"),
        "lat": np.asarray(lat, dtype=float),
        "lon": np.asarray(lon, dtype=float),
        "year": np.array([m[0] for m in months]),
        "month": np.array([m[1] for m in months]),
        "product": np.array([g[1] for g in ordered]),
    }


def arid_zones(normal: pd.DataFrame) -> set[str]:
    """Zonas de la costa desértica: menos de `ARID_ANNUAL_MM` al año en CHIRPS."""
    annual: dict[str, float] = {}
    for zone, mm in zip(normal["zone"].tolist(), normal["mm"].tolist(), strict=True):
        annual[str(zone)] = annual.get(str(zone), 0.0) + float(mm)
    return {zone for zone, total in annual.items() if total < ARID_ANNUAL_MM}


def season_table(
    series: pd.DataFrame,
    normal: pd.DataFrame,
    arid: set[str],
    start_year: int,
    products: dict[Month, str],
) -> pd.DataFrame:
    """Lluvia de la temporada por zona y mes, frente a la climatología y a los umbrales.

    `series` trae `zone`, `year`, `month`, `mm` de la temporada; `normal`, `zone`, `month`,
    `mm` (la climatología). Las columnas de salida están en el docstring del módulo.
    """
    table = series.merge(
        normal.rename(columns={"mm": "climatology_mm"}), on=["zone", "month"], how="left"
    )
    if len(table) != len(series) or np.isnan(table["climatology_mm"].to_numpy(float)).any():
        raise ValueError("Hay meses de la temporada sin climatología")
    table = table.sort_values(["zone", "year", "month"], ignore_index=True)
    rain = table["mm"].to_numpy(float)
    normal_mm = table["climatology_mm"].to_numpy(float)
    table["rain_mm"] = rain
    table["ratio_to_climatology"] = rain / np.maximum(normal_mm, MIN_CLIMATOLOGY_MM)
    by_zone = table.groupby("zone", sort=False)
    since_nov = by_zone["mm"].cumsum().to_numpy(float)
    clim_nov = by_zone["climatology_mm"].cumsum().to_numpy(float)
    table["season_ratio_to_date"] = since_nov / np.maximum(clim_nov, MIN_CLIMATOLOGY_MM)
    in_year = table["year"].to_numpy(int) == start_year + 1  # de enero en adelante
    january = table.assign(
        mm=np.where(in_year, rain, 0.0), climatology_mm=np.where(in_year, normal_mm, 0.0)
    ).groupby("zone", sort=False)
    since_jan = january["mm"].cumsum().to_numpy(float)
    clim_jan = january["climatology_mm"].cumsum().to_numpy(float)
    cumulative = since_jan / np.maximum(clim_jan, MIN_CLIMATOLOGY_MM)
    table["cumulative_ratio"] = np.where(in_year, cumulative, np.nan)
    is_arid = table["zone"].isin(sorted(arid)).to_numpy()
    table["arid_coast"] = is_arid
    table["threshold"] = np.where(is_arid, ARID_THRESHOLD, WET_THRESHOLD)
    closing = in_year & np.isin(table["month"].to_numpy(int), CONFIRM_MONTHS)
    table["confirmed"] = closing & (cumulative >= table["threshold"].to_numpy(float))
    table["season"] = season_label(start_year)
    table["product"] = [
        products[(int(y), int(m))] for y, m in zip(table["year"], table["month"], strict=True)
    ]
    return table.reindex(
        columns=[
            "zone",
            "season",
            "year",
            "month",
            "rain_mm",
            "climatology_mm",
            "ratio_to_climatology",
            "season_ratio_to_date",
            "cumulative_ratio",
            "arid_coast",
            "threshold",
            "confirmed",
            "product",
        ]
    )


def validate_season(table: pd.DataFrame, zones: set[str]) -> None:
    """Todas las zonas con los mismos meses, lluvias finitas y no negativas."""
    if set(table["zone"]) != zones:
        raise ValueError("La temporada debe traer todas las zonas del catálogo")
    if len(set(Counter(table["zone"].tolist()).values())) != 1:
        raise ValueError("Las zonas tienen distinta cantidad de meses")
    values = table[["rain_mm", "ratio_to_climatology", "season_ratio_to_date"]].to_numpy(float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Hay lluvias vacías, infinitas o negativas en la temporada")


Axes = tuple[np.ndarray, np.ndarray]  # latitud y longitud de los centros de píxel


def same_grid(first: Axes, second: Axes) -> bool:
    """Si dos recortes caen en los mismos píxeles (con una tolerancia chica)."""
    return all(
        a.shape == b.shape and np.allclose(a, b, atol=ALIGNMENT_TOLERANCE)
        for a, b in zip(first, second, strict=True)
    )


def _read_final(wanted: Sequence[Month]) -> tuple[list[tuple[Month, str, np.ndarray]], Axes | None]:
    """Meses del final por rangos de bytes del NetCDF de cada año; los que no estén, no salen."""
    out: list[tuple[Month, str, np.ndarray]] = []
    axes: Axes | None = None
    for year in sorted({y for y, _ in wanted}):
        mine = [m for m in wanted if m[0] == year]
        try:
            crop = read_netcdf_crop(
                FINAL_URL.format(year=year), lambda y, m, mine=mine: window_slice(y, m, mine)
            )
        except NoMonthsError:
            continue
        except (OSError, RuntimeError):
            logger.info("El NetCDF final de %d no está disponible", year)
            continue
        if axes is not None and not same_grid(axes, (crop["lat"], crop["lon"])):
            raise ValueError("Los NetCDF de dos años no tienen la misma grilla")
        axes = (crop["lat"], crop["lon"])
        out.extend(
            ((int(y), int(m)), FINAL, grid)
            for y, m, grid in zip(crop["year"], crop["month"], crop["precip"], strict=True)
        )
        logger.info("Final %d: %d meses", year, len(crop["year"]))
    return out, axes


def _read_preliminary(year: int, month: int) -> tuple[np.ndarray, Axes] | None:
    """Recorte del GeoTIFF preliminar del mes, o None si todavía no está publicado."""
    url = PRELIM_URL.format(year=year, month=month)
    if not url.startswith(CHC_HOST):
        raise ValueError(f"URL inesperada: {url}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310  # host fijo
                body = response.read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(5 * (attempt + 1))
    else:
        raise AssertionError("inalcanzable")
    image = importlib.import_module("PIL.Image")  # viene con el grupo etl (pdfplumber)
    with image.open(io.BytesIO(body)) as tif:
        if tif.size != (7200, 2400) or tif.mode != "F":
            raise ValueError(f"El GeoTIFF preliminar tiene un formato inesperado: {tif.size}")
        grid = np.asarray(tif, dtype=float)
    cropped, lat, lon = crop_north_up_grid(grid, GLOBAL_WEST, GLOBAL_NORTH, GLOBAL_STEP)
    return cropped, (lat, lon)


def _download(wanted: Sequence[Month]) -> dict[str, np.ndarray]:
    """El final de cada mes que ya salió y el preliminar del resto, en orden."""
    grids, axes = _read_final(wanted)
    have = {g[0] for g in grids}
    for year, month in wanted:
        if (year, month) in have:
            continue
        found = _read_preliminary(year, month)
        if found is None:
            logger.info("%d-%02d no está publicado todavía", year, month)
            break  # los meses siguientes tampoco
        grid, prelim_axes = found
        if axes is not None and not same_grid(axes, prelim_axes):
            raise ValueError("El final y el preliminar no tienen la misma grilla")
        axes = prelim_axes
        grids.append(((year, month), PRELIMINARY, grid))
        logger.info("Preliminar %d-%02d", year, month)
    if axes is None:
        raise ValueError("No se pudo leer ningún mes de CHIRPS")
    return stack_months(grids, axes[0], axes[1])


def _crop(
    offline: bool, start_year: int, wanted: Sequence[Month]
) -> tuple[dict[str, np.ndarray], date]:
    raw = DATA_DIR / "raw"
    if offline:
        files = sorted(raw.glob(f"{RAW_PREFIX}{start_year}_*.npz"))
        if not files:
            raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
        downloaded_on = date.fromisoformat(files[-1].stem.rsplit("_", 1)[-1])
        with np.load(files[-1], allow_pickle=False) as saved:
            return {name: saved[name] for name in saved.files}, downloaded_on
    downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
    crop = _download(wanted)
    np.savez_compressed(
        raw / f"{RAW_PREFIX}{start_year}_{downloaded_on.isoformat()}.npz",
        precip=crop["precip"],
        lat=crop["lat"],
        lon=crop["lon"],
        year=crop["year"],
        month=crop["month"],
        product=crop["product"],
    )
    return crop, downloaded_on


def _log_summary(table: pd.DataFrame) -> None:
    stamps = (table["year"] * 12 + table["month"] - 1).tolist()
    year, month0 = divmod(max(stamps), 12)
    last = [s == max(stamps) for s in stamps]
    ratios = table.loc[last, "ratio_to_climatology"].tolist()
    confirmed = {
        z for z, c in zip(table["zone"].tolist(), table["confirmed"].tolist(), strict=True) if c
    }
    logger.info(
        "Último mes %d-%02d: %d zonas, cociente mediano %.2f, %d confirmadas",
        year,
        month0 + 1,
        len(ratios),
        float(np.median(ratios)),
        len(confirmed),
    )
    for zone in ("trujillo", "el_porvenir", "huanchaco", "chocope", "huamachuco"):
        mine = [z == zone for z in table["zone"].tolist()]
        logger.info(
            "  %s (cociente por mes): %s; desde noviembre: %.2f",
            zone,
            [round(float(r), 2) for r in table.loc[mine, "ratio_to_climatology"].tolist()],
            float(table.loc[mine, "season_ratio_to_date"].tolist()[-1]),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Lluvia de la temporada en curso (CHIRPS v3.0)")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    parser.add_argument("--season-start", type=int, help="año de noviembre de otra temporada")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    processed = DATA_DIR / "processed"
    for name, hint in (
        ("districts.parquet", "scripts/districts.py"),
        ("zone_rainfall_climatology.parquet", "scripts/zone_rainfall.py"),
    ):
        if not (processed / name).is_file():
            raise SystemExit(f"Falta {name}: corre antes {hint}")
    today = datetime.now(tz=ZoneInfo("America/Lima")).date()
    start_year, wanted = season_months(today, args.season_start)
    logger.info(
        "Temporada %s: %d meses hasta %d-%02d", season_label(start_year), len(wanted), *wanted[-1]
    )

    crop, downloaded_on = _crop(args.offline, start_year, wanted)
    precip = np.asarray(crop["precip"], dtype=float)
    years, months = np.asarray(crop["year"]), np.asarray(crop["month"])
    products = {
        (int(y), int(m)): str(p) for y, m, p in zip(years, months, crop["product"], strict=True)
    }
    pixels = zone_pixels(
        processed / "districts.parquet", crop["lat"], crop["lon"], land_mask(precip)
    )
    normal = pd.read_parquet(processed / "zone_rainfall_climatology.parquet")
    expected = normal.drop_duplicates("zone").set_index("zone")["n_pixels"].to_dict()
    actual = pixels.groupby("zone").size().to_dict()
    different = sorted(str(z) for z, n in expected.items() if actual.get(z, 0) != n)
    if different:
        logger.warning("Zonas con otra cantidad de píxeles que la climatología: %s", different)

    series = zone_series(precip, years, months, pixels)
    table = season_table(series, normal, arid_zones(normal), start_year, products)
    validate_season(table, set(normal["zone"]))
    table = table.assign(source=SOURCE, downloaded_on=downloaded_on)
    table.to_parquet(processed / "zone_rainfall_current.parquet", index=False)
    logger.info("%d filas → zone_rainfall_current", len(table))
    _log_summary(table)


if __name__ == "__main__":
    main()
