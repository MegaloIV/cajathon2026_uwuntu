"""ETL del riesgo por zona y mes: exposición de la zona × forma de la temporada de lluvias.

Fuente de la estacionalidad: NASA POWER, API de climatología (`temporal/climatology/
regional`), parámetro `PRECTOTCORR` (lluvia corregida, mm/día), promedio mensual de enero
de 2001 a diciembre de 2025 sobre la grilla de MERRA-2 (0.5° × 0.625°). Es pública, sin
clave ni registro. La fuente prevista, SENAMHI PISCO en el IRI Data Library, ahora pide
iniciar sesión, por eso no se usa (ver docs/backend/fuentes-datos-etl.md, 2.5).

Método (docs/backend/fuentes-datos-etl.md, 2.5):
1. Para cada distrito, la celda de la grilla más cercana a su punto (`districts.parquet`).
2. Forma de la temporada: lluvia de cada mes ÷ la del mes más lluvioso de esa celda (0..1).
3. `risk = exposure × rain_profile`, con la exposición de scripts/cenepred.py.

No se multiplica por la probabilidad del escenario: el motor ya la aplica aparte (pondera
P(atraso) con las probabilidades de cada escenario y, en la planificación, escala el riesgo
con el estado ENFEN frente al estado no activo). Multiplicarla aquí la contaría dos veces
y dejaría todas las zonas bajo el umbral de alerta (`ZONE_ALERT_THRESHOLD`).

Límites: MERRA-2 es gruesa y en la costa desértica mezcla la lluvia de la sierra vecina.
Eso sirve para huaicos (las quebradas bajan de la sierra), pero adelanta un poco la
temporada en la costa (octubre a diciembre salen con algo de lluvia).

Salida: data/processed/zone_monthly_risk.parquet con `zone`, `month` (1..12), `risk`
(0..1), `rain_profile`, `exposure`, `source` y `downloaded_on`.

Uso (desde backend/, después de scripts/cenepred.py):
    uv run python scripts/zone_monthly_risk.py            # descarga la climatología
    uv run python scripts/zone_monthly_risk.py --offline  # usa la última copia de data/raw/
"""

import argparse
import json
import logging
import time
import urllib.request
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
SOURCE = (
    "Exposición: CENEPRED + Overture (scripts/cenepred.py); temporada de lluvias: NASA POWER "
    "(MERRA-2), climatología mensual de PRECTOTCORR 2001-2025"
)
RAW_PREFIX = "nasa_power_climatology_"
MAX_CELL_DISTANCE = 0.75  # grados: más lejos, el distrito queda fuera de la grilla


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


def nearest_cells(zones: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """Celda más cercana a cada zona: `zone`, `lon`, `lat` de la celda y la distancia."""
    grid = cells[["lon", "lat"]].drop_duplicates().to_numpy()
    points = zones[["lon", "lat"]].to_numpy(dtype=float)
    # Distancia en grados, con la longitud corregida por la latitud.
    dx = (points[:, None, 0] - grid[None, :, 0]) * np.cos(np.radians(points[:, None, 1]))
    dy = points[:, None, 1] - grid[None, :, 1]
    dist = np.hypot(dx, dy)
    best = dist.argmin(axis=1)
    far = dist[np.arange(len(points)), best] > MAX_CELL_DISTANCE
    if far.any():
        raise ValueError(f"Zonas fuera de la grilla: {zones.loc[far, 'zone'].tolist()}")
    return pd.DataFrame(
        {"zone": zones["zone"].to_numpy(), "lon": grid[best, 0], "lat": grid[best, 1]}
    )


def monthly_risk(
    exposure: pd.DataFrame, zone_cells: pd.DataFrame, profiles: pd.DataFrame
) -> pd.DataFrame:
    """Riesgo por zona y mes = exposición × forma de la temporada (0..1)."""
    if len(set(exposure["zone"])) != len(exposure):
        raise ValueError("Zonas repetidas en la exposición")
    table = (
        zone_cells.merge(profiles, on=["lon", "lat"], how="left")
        .merge(exposure[["zone", "exposure"]], on="zone", how="inner")
        .sort_values(["zone", "month"], ignore_index=True)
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


def _climatology(offline: bool) -> tuple[dict[str, Any], date]:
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

    payload, downloaded_on = _climatology(args.offline)
    profiles = rain_profiles(parse_power_climatology(payload))
    processed = DATA_DIR / "processed"
    zones = pd.read_parquet(processed / "districts.parquet", columns=["id", "lon", "lat"])
    zones = zones.rename(columns={"id": "zone"})
    exposure_path = processed / "zone_exposure.parquet"
    if not exposure_path.is_file():
        raise SystemExit("Falta zone_exposure.parquet: corre antes scripts/cenepred.py")
    exposure = pd.read_parquet(exposure_path, columns=["zone", "exposure"])

    table = monthly_risk(exposure, nearest_cells(zones, profiles), profiles)
    validate_risk(table, set(zones["zone"]))
    table["source"] = SOURCE
    table["downloaded_on"] = downloaded_on
    out = processed / "zone_monthly_risk.parquet"
    table.to_parquet(out, index=False)

    trujillo = table.loc[table["zone"] == "trujillo", "rain_profile"].round(2).tolist()
    logger.info("%d zonas × 12 meses → %s", table["zone"].nunique(), out.name)
    logger.info("Forma de la temporada en Trujillo (ene..dic): %s", trujillo)


if __name__ == "__main__":
    main()
