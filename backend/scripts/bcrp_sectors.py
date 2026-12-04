"""ETL del BCRP: temporada mensual de cada sector (12 factores que promedian 1.0).

Fuente: API de BCRPData (https://estadisticas.bcrp.gob.pe/estadisticas/series/). Método
de docs/backend/fuentes-datos-etl.md §2.1:

1. Serie mensual de cada sector desde FIRST_YEAR.
2. Cada mes se divide entre el promedio móvil centrado de 12 meses (quita la tendencia).
3. Se excluyen los años de Niño (1998, 2017, 2023) y los de la pandemia (2020, 2021),
   para quedarse con la temporada de un año normal.
4. Se promedia por mes calendario y se normaliza para que los 12 factores promedien 1.0.

Series de La Libertad cuando el BCRP las tiene por mes (turismo, agroexportación). Para
el resto, la serie nacional del sector: BCRPData no publica índices mensuales por sector
de La Libertad, y la *Síntesis* de la sucursal Trujillo no se puede descargar por script.

Salidas en data/processed/:
- bcrp_series.parquet: las series completas, con los años de Niño (para shock_analogs.py).
- sector_seasonality.parquet: 12 factores por sector. Cada giro del catálogo usa los de su
  sector (columna `bcrp_sector` de la tabla `business_types`).

Uso (desde backend/):
    uv run python scripts/bcrp_sectors.py            # descarga y guarda copia en data/raw/
    uv run python scripts/bcrp_sectors.py --offline  # usa la última copia de data/raw/
"""

import argparse
import json
import logging
import math
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

logger = logging.getLogger("bcrp_sectors")

API = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api/{code}/json/{start}/{end}"
SOURCE = "BCRPData (Banco Central de Reserva del Perú)"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

FIRST_YEAR = 2006
# Niño costero (ICEN) y pandemia: no representan la temporada de un año normal.
EXCLUDED_YEARS = frozenset({2017, 2020, 2021, 2023})
MIN_YEARS = 5

Geography = Literal["La Libertad", "Perú"]


@dataclass(frozen=True)
class SectorSeries:
    sector: str  # id del sector; va en business_types.bcrp_sector
    series_id: str  # código de BCRPData
    name: str
    geography: Geography


SECTORS: tuple[SectorSeries, ...] = (
    SectorSeries("agriculture", "PN01756AM", "Agropecuario - Agrícola (índice 2007 = 100)", "Perú"),
    SectorSeries("livestock", "PN01757AM", "Agropecuario - Pecuario (índice 2007 = 100)", "Perú"),
    SectorSeries(
        "agroexport",
        "RD38347BM",
        "Exportaciones no tradicionales agropecuarias de La Libertad (US$ FOB)",
        "La Libertad",
    ),
    SectorSeries("fishing", "PN01758AM", "Pesca (índice 2007 = 100)", "Perú"),
    SectorSeries(
        "manufacturing", "PN02028AM", "Manufactura no primaria (índice 2007 = 100)", "Perú"
    ),
    SectorSeries("footwear", "PN02047AM", "Manufactura - Calzado (índice 2007 = 100)", "Perú"),
    SectorSeries(
        "apparel", "PN02045AM", "Manufactura - Prendas de vestir (índice 2007 = 100)", "Perú"
    ),
    SectorSeries("bakery", "PN02032AM", "Manufactura - Panadería (índice 2007 = 100)", "Perú"),
    SectorSeries("furniture", "PN02050AM", "Manufactura - Muebles (índice 2007 = 100)", "Perú"),
    SectorSeries(
        "printing",
        "PN02055AM",
        "Manufactura - Actividades de impresión (índice 2007 = 100)",
        "Perú",
    ),
    SectorSeries(
        "metalworking", "PN02073AM", "Manufactura - Productos metálicos (índice 2007 = 100)", "Perú"
    ),
    SectorSeries("construction", "PN01766AM", "Construcción (índice 2007 = 100)", "Perú"),
    SectorSeries("retail", "PN01767AM", "Comercio (índice 2007 = 100)", "Perú"),
    SectorSeries("services", "PN01768AM", "Otros servicios (índice 2007 = 100)", "Perú"),
    SectorSeries(
        "tourism",
        "RD13446DM",
        "Pernoctaciones en establecimientos de hospedaje de La Libertad",
        "La Libertad",
    ),
)

_MONTHS = {
    "ene": 1,
    "feb": 2,
    "mar": 3,
    "abr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "ago": 8,
    "sep": 9,
    "set": 9,
    "oct": 10,
    "nov": 11,
    "dic": 12,
}


def parse_period(name: str) -> date:
    """'Ene.2024' → date(2024, 1, 1)."""
    month, year = name.strip().split(".")
    number = _MONTHS.get(month[:3].lower())
    if number is None:
        raise ValueError(f"Mes desconocido en el período de BCRPData: {name!r}")
    return date(int(year), number, 1)


def parse_value(raw: str) -> float:
    """Número de BCRPData; 'n.d.' (no disponible) o un valor no finito → NaN."""
    try:
        value = float(raw)
    except ValueError:
        return float("nan")
    return value if math.isfinite(value) else float("nan")  # "inf" no es un dato


def parse_response(payload: dict[str, Any], series_id: str) -> pd.DataFrame:
    """Respuesta JSON de una sola serie → filas (series_id, period, value)."""
    rows = [
        {
            "series_id": series_id,
            "period": parse_period(p["name"]),
            "value": parse_value(p["values"][0]),
        }
        for p in payload["periods"]
    ]
    return pd.DataFrame(rows, columns=["series_id", "period", "value"])


def parse_json(text: str) -> dict[str, Any]:
    """JSON de la API ignorando lo que venga después.

    A veces el servidor agrega una advertencia de PHP en HTML tras el JSON.
    """
    payload, _ = json.JSONDecoder().raw_decode(text.lstrip())
    return payload


def fetch(series_id: str, last_year: int, start_year: int = FIRST_YEAR - 1) -> dict[str, Any]:
    """Serie mensual de BCRPData desde enero de `start_year` hasta diciembre de `last_year`."""
    url = API.format(code=series_id, start=f"{start_year}-1", end=f"{last_year}-12")
    if not url.startswith("https://"):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310  (https comprobado)
                return parse_json(r.read().decode("utf-8", errors="replace"))
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")


def centered_moving_average(values: np.ndarray) -> np.ndarray:
    """Promedio móvil centrado 2×12: 13 meses, la mitad de peso en las puntas."""
    weights = np.r_[0.5, np.ones(11), 0.5] / 12
    out = np.full(len(values), np.nan)
    if len(values) >= 13:
        out[6:-6] = np.convolve(values, weights, mode="valid")
    return out


@dataclass(frozen=True)
class Seasonality:
    factors: np.ndarray  # 12 factores, promedio 1.0; índice 0 = enero
    std: np.ndarray  # dispersión de cada mes entre años (misma escala)
    years_used: int


def seasonal_ratios(
    series: pd.Series,
    excluded_years: frozenset[int] = EXCLUDED_YEARS,
    first_year: int = FIRST_YEAR,
) -> pd.DataFrame:
    """Cociente de cada mes contra el promedio móvil centrado: columnas year, month, ratio.

    Los años excluidos se quitan *antes* del promedio móvil: si no, el Niño de 2017 baja
    el promedio de fines de 2016 y comienzos de 2018 e infla sus factores. Se descarga
    un año antes de `first_year` para que el promedio exista desde enero de `first_year`.
    Solo quedan los meses de `first_year` en adelante, fuera de los años excluidos y con
    cociente finito. Las usa `seasonal_factors` y el modelo de `bayes_seasonality.py`.
    """
    idx = pd.DatetimeIndex(pd.to_datetime(series.index))
    full = pd.date_range(idx.min(), idx.max(), freq="MS")
    values = pd.Series(series.to_numpy(dtype=float), index=idx).reindex(full).to_numpy()
    years = full.year.to_numpy()
    months = full.month.to_numpy()

    excluded = np.isin(years, list(excluded_years))
    trend = centered_moving_average(np.where(excluded, np.nan, values))
    ratio = values / trend
    keep = (years >= first_year) & ~excluded & np.isfinite(ratio)
    return pd.DataFrame({"year": years[keep], "month": months[keep], "ratio": ratio[keep]})


def seasonal_factors(
    series: pd.Series,
    excluded_years: frozenset[int] = EXCLUDED_YEARS,
    first_year: int = FIRST_YEAR,
) -> Seasonality:
    """Factores estacionales de una serie mensual indexada por el primer día de cada mes."""
    ratios = seasonal_ratios(series, excluded_years, first_year)
    by_month = [ratios.loc[ratios["month"] == m, "ratio"].to_numpy() for m in range(1, 13)]
    counts = {m: len(r) for m, r in enumerate(by_month, start=1)}
    if min(counts.values()) < MIN_YEARS:
        raise ValueError(f"Pocos años normales para calcular la temporada: {counts}")
    mean = np.array([r.mean() for r in by_month])
    scale = mean.mean()
    return Seasonality(
        factors=mean / scale,
        std=np.array([r.std(ddof=1) for r in by_month]) / scale,
        years_used=len(np.unique(ratios["year"].to_numpy())),
    )


def build_seasonality(series: pd.DataFrame, downloaded_on: date) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for sec in SECTORS:
        sub = series[series["series_id"] == sec.series_id]
        values = np.asarray(sub["value"], dtype=float)
        result = seasonal_factors(pd.Series(values, index=pd.DatetimeIndex(sub["period"])))
        rows.extend(
            {
                "sector": sec.sector,
                "month": m + 1,
                "factor": round(float(result.factors[m]), 4),
                "std": round(float(result.std[m]), 4),
                "series_id": sec.series_id,
                "series_name": sec.name,
                "geography": sec.geography,
                "years_used": result.years_used,
                "source": SOURCE,
                "downloaded_on": downloaded_on,
            }
            for m in range(12)
        )
    return pd.DataFrame(rows)


def _latest_raw() -> Path:
    files = sorted((DATA_DIR / "raw").glob("bcrp_series_*.json"))
    if not files:
        raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
    return files[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL del BCRP: temporada mensual por sector")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.offline:
        raw_path = _latest_raw()
        payloads: dict[str, Any] = json.loads(raw_path.read_text())
        downloaded_on = date.fromisoformat(raw_path.stem.removeprefix("bcrp_series_"))
    else:
        downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
        payloads = {}
        for sec in SECTORS:
            logger.info("Descargando %s (%s)", sec.series_id, sec.sector)
            payloads[sec.series_id] = fetch(sec.series_id, downloaded_on.year)
        raw_path = DATA_DIR / "raw" / f"bcrp_series_{downloaded_on.isoformat()}.json"
        raw_path.write_text(json.dumps(payloads, ensure_ascii=False))

    by_id = {sec.series_id: sec for sec in SECTORS}
    series = pd.concat([parse_response(payloads[sid], sid) for sid in by_id], ignore_index=True)
    series["sector"] = series["series_id"].map(lambda sid: by_id[sid].sector)
    series["source"] = SOURCE
    series["downloaded_on"] = downloaded_on
    seasonality = build_seasonality(series, downloaded_on)

    out = DATA_DIR / "processed"
    series.to_parquet(out / "bcrp_series.parquet", index=False)
    seasonality.to_parquet(out / "sector_seasonality.parquet", index=False)
    logger.info("%d filas → bcrp_series.parquet", len(series))
    logger.info("%d sectores → sector_seasonality.parquet", seasonality["sector"].nunique())


if __name__ == "__main__":
    main()
