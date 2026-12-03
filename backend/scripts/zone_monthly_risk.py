"""ETL del riesgo por zona y mes: exposición de la zona × forma de la temporada de lluvias.

Fuente de la estacionalidad, en este orden:
1. CHIRPS v3.0 a 0.05°, si existe `zone_rainfall_climatology.parquet` (scripts/
   zone_rainfall.py): climatología mensual de 1991 a 2020 promediada sobre cada distrito.
2. Si no, NASA POWER, API de climatología (`temporal/climatology/regional`), parámetro
   `PRECTOTCORR` (lluvia corregida, mm/día), promedio mensual de 2001 a 2025 sobre la grilla
   de MERRA-2 (0.5° × 0.625°). Es pública, sin clave ni registro.
La fuente prevista, SENAMHI PISCO en el IRI Data Library, ahora pide iniciar sesión, por eso
no se usa (ver docs/backend/fuentes-datos-etl.md, 2.5).

Método (docs/backend/fuentes-datos-etl.md, 2.5):
1. Lluvia mensual de cada distrito: con CHIRPS, la de su climatología; con NASA POWER, la de
   la celda de la grilla más cercana a su punto (`districts.parquet`).
2. Forma de la temporada: lluvia de cada mes ÷ la del mes más lluvioso (0..1).
   Con CHIRPS, los distritos de la costa desértica (menos de `ARID_ANNUAL_MM` al año) toman
   la forma del distrito no árido más cercano (`profile_zone`): ahí CHIRPS solo tiene un
   piso de ruido de 3 a 8 mm en todos los meses, que daría una forma plana, y lo que los
   golpea son las lluvias de la sierra que bajan por las quebradas.
3. `risk = exposure × rain_profile`, con la exposición de scripts/cenepred.py.

No se multiplica por la probabilidad del escenario: el motor ya la aplica aparte (pondera
P(atraso) con las probabilidades de cada escenario y, en la planificación, escala el riesgo
con el estado ENFEN frente al estado no activo). Multiplicarla aquí la contaría dos veces
y dejaría todas las zonas bajo el umbral de alerta (`ZONE_ALERT_THRESHOLD`).

Límites: con NASA POWER (MERRA-2, gruesa) la costa mezcla la lluvia de la sierra vecina y
octubre sale con algo de lluvia. Con CHIRPS, la costa toma la forma de la sierra baja más
cercana, que no es su cuenca exacta.

Salida: data/processed/zone_monthly_risk.parquet con `zone`, `month` (1..12), `risk`
(0..1), `rain_profile`, `exposure`, `profile_zone`, `source` y `downloaded_on`.

Uso (desde backend/, después de scripts/cenepred.py y, si se quiere CHIRPS,
scripts/zone_rainfall.py):
    uv run python scripts/zone_monthly_risk.py            # descarga NASA POWER si hace falta
    uv run python scripts/zone_monthly_risk.py --offline  # usa la última copia de data/raw/
"""

import argparse
import json
import logging
import time
import urllib.request
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

logger = logging.getLogger("zone_monthly_risk")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
POWER_HOST = "https://power.larc.nasa.gov/"
# Recuadro de La Libertad con margen (la API pide al menos 2° por lado).
POWER_URL = (
    POWER_HOST + "api/temporal/climatology/regional?parameters=PRECTOTCORR&community=AG"
    "&latitude-min=-9.5&latitude-max=-6.5&longitude-min=-79.75&longitude-max=-76.75"
    "&format=JSON"
)
PARAMETER = "PRECTOTCORR"
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
SOURCE_POWER = (
    "Exposición: CENEPRED + Overture (scripts/cenepred.py); temporada de lluvias: NASA POWER "
    "(MERRA-2), climatología mensual de PRECTOTCORR 2001-2025"
)
SOURCE_CHIRPS = (
    "Exposición: CENEPRED + Overture (scripts/cenepred.py); temporada de lluvias: CHIRPS v3.0, "
    "climatología mensual 1991-2020 por distrito (scripts/zone_rainfall.py); la costa árida "
    "toma la forma del distrito no árido más cercano"
)
RAW_PREFIX = "nasa_power_climatology_"
CHIRPS_CLIMATOLOGY = "zone_rainfall_climatology.parquet"
MAX_CELL_DISTANCE = 0.75  # grados: más lejos, el distrito queda fuera de la grilla
ARID_ANNUAL_MM = 200.0  # menos de esto al año en CHIRPS: costa desértica


def parse_power_climatology(payload: dict[str, Any]) -> pd.DataFrame:
    """Respuesta de NASA POWER → `lon`, `lat`, `month` (1..12), `rain` (mm/día)."""
    fill = payload.get("header", {}).get("fill_value", -999.0)
    rows = []
    for feature in payload.get("features", []):
        lon, lat = feature["geometry"]["coordinates"][:2]
        values = feature["properties"]["parameter"][PARAMETER]
        for month, key in enumerate(MONTHS, start=1):
            rain = float(values[key])
            if rain == fill or rain < 0:
                raise ValueError(f"Lluvia sin dato en ({lon}, {lat}), {key}")
            rows.append({"lon": float(lon), "lat": float(lat), "month": month, "rain": rain})
    if not rows:
        raise ValueError("La respuesta de NASA POWER no trae celdas")
    return pd.DataFrame(rows)


def rain_profiles(climatology: pd.DataFrame) -> pd.DataFrame:
    """Forma de la temporada por celda: cada mes ÷ el mes más lluvioso (0..1)."""
    peak = np.asarray(climatology.groupby(["lon", "lat"])["rain"].transform("max"), float)
    rain = climatology["rain"].to_numpy(dtype=float)
    profile = np.divide(rain, peak, out=np.zeros_like(rain), where=peak > 0)
    return climatology.assign(rain_profile=profile)


def _nearest(points: np.ndarray, targets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Índice del objetivo más cercano a cada punto y su distancia en grados."""
    # Distancia en grados, con la longitud corregida por la latitud.
    dx = (points[:, None, 0] - targets[None, :, 0]) * np.cos(np.radians(points[:, None, 1]))
    dy = points[:, None, 1] - targets[None, :, 1]
    dist = np.hypot(dx, dy)
    best = dist.argmin(axis=1)
    return best, dist[np.arange(len(points)), best]


def nearest_cells(zones: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """Celda más cercana a cada zona: `zone`, `lon`, `lat` de la celda."""
    grid = cells[["lon", "lat"]].drop_duplicates().to_numpy()
    best, dist = _nearest(zones[["lon", "lat"]].to_numpy(dtype=float), grid)
    far = dist > MAX_CELL_DISTANCE
    if far.any():
        raise ValueError(f"Zonas fuera de la grilla: {zones.loc[far, 'zone'].tolist()}")
    return pd.DataFrame(
        {"zone": zones["zone"].to_numpy(), "lon": grid[best, 0], "lat": grid[best, 1]}
    )


def power_zone_profiles(zones: pd.DataFrame, payload: dict[str, Any]) -> pd.DataFrame:
    """Forma de la temporada por zona con NASA POWER: la de la celda más cercana."""
    profiles = rain_profiles(parse_power_climatology(payload))
    table = nearest_cells(zones, profiles).merge(profiles, on=["lon", "lat"], how="left")
    return pd.DataFrame(
        {
            "zone": table["zone"].to_numpy(),
            "month": table["month"].to_numpy(dtype=int),
            "rain_profile": table["rain_profile"].to_numpy(dtype=float),
            "profile_zone": table["zone"].to_numpy(),
        }
    )


def chirps_zone_profiles(climatology: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    """Forma de la temporada por zona con CHIRPS; la costa árida toma la del vecino no árido.

    `climatology` trae `zone`, `month`, `mm`; `zones`, `zone`, `lon`, `lat`.
    """
    grid = climatology.pivot_table(index="zone", columns="month", values="mm", aggfunc="mean")
    if [int(m) for m in grid.columns] != list(range(1, 13)) or grid.isna().to_numpy().any():
        raise ValueError("La climatología de CHIRPS debe tener los 12 meses de cada zona")
    names = np.array([str(z) for z in grid.index])
    if set(names) != {str(z) for z in zones["zone"]}:
        raise ValueError("La climatología de CHIRPS no tiene las mismas zonas que el catálogo")
    points = zones.set_index("zone").reindex(index=names, columns=["lon", "lat"])
    xy = points.to_numpy(dtype=float)
    rain = grid.to_numpy(dtype=float)
    wet = rain.sum(axis=1) >= ARID_ANNUAL_MM
    if not wet.any():
        raise ValueError(f"Ninguna zona llega a {ARID_ANNUAL_MM} mm al año")
    best, _ = _nearest(xy, xy[wet])
    donor = np.where(wet, np.arange(len(names)), np.flatnonzero(wet)[best])
    peak = rain.max(axis=1, keepdims=True)
    shape = np.divide(rain, peak, out=np.zeros_like(rain), where=peak > 0)
    return pd.DataFrame(
        {
            "zone": np.repeat(names, 12),
            "month": np.tile(np.arange(1, 13), len(names)),
            "rain_profile": shape[donor].ravel(),
            "profile_zone": np.repeat(names[donor], 12),
        }
    )


def zone_profiles(
    processed: Path,
    zones: pd.DataFrame,
    load_power: Callable[[], tuple[dict[str, Any], date]],
) -> tuple[pd.DataFrame, str, date]:
    """Forma de la temporada por zona: CHIRPS si está su climatología; si no, NASA POWER."""
    chirps = processed / CHIRPS_CLIMATOLOGY
    if chirps.is_file():
        climatology = pd.read_parquet(chirps, columns=["zone", "month", "mm", "downloaded_on"])
        downloaded_on = date.fromisoformat(str(max(climatology["downloaded_on"]))[:10])
        profiles = chirps_zone_profiles(climatology, zones)
        return profiles, SOURCE_CHIRPS, downloaded_on
    payload, downloaded_on = load_power()
    return power_zone_profiles(zones, payload), SOURCE_POWER, downloaded_on


def monthly_risk(exposure: pd.DataFrame, profiles: pd.DataFrame) -> pd.DataFrame:
    """Riesgo por zona y mes = exposición × forma de la temporada (0..1)."""
    if len(set(exposure["zone"])) != len(exposure):
        raise ValueError("Zonas repetidas en la exposición")
    table = profiles.merge(exposure[["zone", "exposure"]], on="zone", how="inner").sort_values(
        ["zone", "month"], ignore_index=True
    )
    exposure_values = table["exposure"].to_numpy(dtype=float)
    profile = table["rain_profile"].to_numpy(dtype=float)
    return pd.DataFrame(
        {
            "zone": table["zone"].to_numpy(),
            "month": table["month"].to_numpy(dtype=int),
            "risk": np.clip(exposure_values * profile, 0, 1),
            "rain_profile": profile,
            "exposure": exposure_values,
            "profile_zone": table["profile_zone"].to_numpy(),
        }
    )


def validate_risk(table: pd.DataFrame, zones: set[str]) -> None:
    """Doce meses por zona del catálogo y el riesgo entre 0 y 1."""
    months: dict[str, set[int]] = {}
    for zone, month in zip(table["zone"], table["month"], strict=True):
        months.setdefault(str(zone), set()).add(int(month))
    complete = all(m == set(range(1, 13)) for m in months.values())
    if set(months) != zones or not complete or len(table) != 12 * len(zones):
        raise ValueError("Cada zona del catálogo debe tener exactamente 12 meses")
    risk = table["risk"].to_numpy(dtype=float)
    if np.isnan(risk).any() or (risk < 0).any() or (risk > 1).any():
        raise ValueError("Hay riesgos vacíos o fuera de 0..1")


def fetch(url: str) -> str:
    """Texto de una URL de NASA POWER (tres intentos)."""
    if not url.startswith(POWER_HOST):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310  (dominio comprobado)
                return r.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")


def _power_climatology(offline: bool) -> tuple[dict[str, Any], date]:
    raw = DATA_DIR / "raw"
    if offline:
        files = sorted(raw.glob(f"{RAW_PREFIX}*.json"))
        if not files:
            raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
        downloaded_on = date.fromisoformat(files[-1].stem.removeprefix(RAW_PREFIX))
        return json.loads(files[-1].read_text()), downloaded_on
    downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
    logger.info("Descargando la climatología de lluvia de NASA POWER")
    text = fetch(POWER_URL)
    (raw / f"{RAW_PREFIX}{downloaded_on.isoformat()}.json").write_text(text)
    return json.loads(text), downloaded_on


def main() -> None:
    parser = argparse.ArgumentParser(description="Riesgo por zona y mes (exposición × lluvias)")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    processed = DATA_DIR / "processed"
    zones = pd.read_parquet(processed / "districts.parquet", columns=["id", "lon", "lat"])
    zones = zones.rename(columns={"id": "zone"})
    exposure_path = processed / "zone_exposure.parquet"
    if not exposure_path.is_file():
        raise SystemExit("Falta zone_exposure.parquet: corre antes scripts/cenepred.py")
    exposure = pd.read_parquet(exposure_path, columns=["zone", "exposure"])
    profiles, source, downloaded_on = zone_profiles(
        processed, zones, lambda: _power_climatology(args.offline)
    )
    logger.info("Temporada de lluvias: %s", "CHIRPS" if source == SOURCE_CHIRPS else "NASA POWER")

    table = monthly_risk(exposure, profiles)
    validate_risk(table, set(zones["zone"]))
    table["source"] = source
    table["downloaded_on"] = downloaded_on
    out = processed / "zone_monthly_risk.parquet"
    table.to_parquet(out, index=False)

    logger.info("%d zonas × 12 meses → %s", table["zone"].nunique(), out.name)
    for zone in ("trujillo", "huamachuco"):
        shape = table.loc[table["zone"] == zone, "rain_profile"].round(2).tolist()
        logger.info("Forma de la temporada en %s (ene..dic): %s", zone, shape)
    october = table[(table["month"] == 10) & (table["risk"] >= 0.30)]
    logger.info("Zonas con riesgo ≥ 0.30 en octubre: %d", len(october))


if __name__ == "__main__":
    main()
