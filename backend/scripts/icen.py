"""ETL del ICEN: probabilidad base de cada escenario climático en un verano.

Fuente: IGP (met.igp.gob.pe), versión oficial del Índice Costero El Niño (ENFEN, 2024) y
lista oficial de eventos El Niño costero con su magnitud. Método de
docs/backend/fuentes-datos-etl.md §2.2, con la lista oficial como base:

1. Cada verano (diciembre a abril) es `normal` si no hay un Niño costero oficial activo
   en alguno de esos meses.
2. Si lo hay, su magnitud es la categoría del ICEN máximo de ese verano, sin pasar la
   magnitud oficial del evento: un evento que empieza en abril (1997) no convierte en
   extraordinario un verano que fue casi neutro.
3. Magnitud → escenario: débil o moderada → heavy_rains, fuerte → strong_nino,
   extraordinaria → extreme_nino.
4. base_probabilities = frecuencia de cada escenario en los veranos completos.

Umbrales del ICEN: los de la nota técnica ENFEN 2012 (la de 2024 no se puede descargar).
Reproducen 23 de las 26 magnitudes oficiales; por eso manda la lista oficial (paso 2).

Salidas en data/processed/:
- icen_monthly.parquet: la serie mensual del ICEN.
- icen_summers.parquet: cada verano con su ICEN máximo, evento oficial y escenario
  (sirve para clasificar los años análogos de shock_analogs.py).
- base_probabilities.parquet: probabilidad de cada escenario.

Uso (desde backend/):
    uv run python scripts/icen.py            # descarga y guarda copia en data/raw/
    uv run python scripts/icen.py --offline  # usa la última copia de data/raw/
"""

import argparse
import html
import logging
import math
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd

logger = logging.getLogger("icen")

ICEN_URL = "http://met.igp.gob.pe/datos/ICEN.txt"
EVENTS_URL = "http://met.igp.gob.pe/datos/lista_eventos_ICEN.html"
SOURCE = "IGP: ICEN oficial y lista de eventos El Niño costero (ENFEN, 2024)"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SUMMER_MONTHS = (12, 1, 2, 3, 4)  # diciembre del año anterior a abril

Magnitude = Literal["neutral", "weak", "moderate", "strong", "extraordinary"]
Scenario = Literal["normal", "heavy_rains", "strong_nino", "extreme_nino"]

MAGNITUDES: tuple[Magnitude, ...] = ("neutral", "weak", "moderate", "strong", "extraordinary")
# Umbrales inferiores del ICEN para cada magnitud cálida (nota técnica ENFEN 2012).
THRESHOLDS: tuple[tuple[float, Magnitude], ...] = (
    (3.0, "extraordinary"),
    (1.7, "strong"),
    (1.0, "moderate"),
    (0.4, "weak"),
)
SCENARIO_BY_MAGNITUDE: dict[Magnitude, Scenario] = {
    "neutral": "normal",
    "weak": "heavy_rains",
    "moderate": "heavy_rains",
    "strong": "strong_nino",
    "extraordinary": "extreme_nino",
}
SCENARIOS: tuple[Scenario, ...] = ("normal", "heavy_rains", "strong_nino", "extreme_nino")

_OFFICIAL_MAGNITUDE: dict[str, Magnitude] = {
    "débil": "weak",
    "moderado": "moderate",
    "fuerte": "strong",
    "extraordinario": "extraordinary",
}


@dataclass(frozen=True)
class NinoEvent:
    start: date
    end: date | None  # None: evento en curso
    magnitude: Magnitude

    def active(self, month: date, last_month: date) -> bool:
        return self.start <= month <= (self.end or last_month)


def parse_icen(text: str) -> pd.Series:
    """ICEN.txt ('año mes valor', comentarios con %) → serie indexada por el 1.º de cada mes."""
    values: dict[date, float] = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("%"):
            continue
        year, month, value = line.split()
        month_start = date(int(year), int(month), 1)
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"Valor del ICEN no numérico en {year}-{month}: {value!r}")
        if month_start in values:
            raise ValueError(f"Mes repetido en el ICEN: {year}-{month}")
        values[month_start] = number
    if not values:
        raise ValueError("El archivo del ICEN no trae valores")
    return pd.Series(values, name="icen").sort_index()


def parse_events(page: str) -> list[NinoEvent]:
    """Tabla 'El Niño Costero' de la lista oficial (sin la de La Niña)."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    try:
        section = text.split("El Niño Costero", 1)[1].split("La Niña Costera", 1)[0]
    except IndexError as e:
        raise ValueError("La página de eventos cambió de formato") from e
    pattern = re.compile(
        r"(\d{4})\s+(\d{1,2})\s+(?:(\d{4})\s+(\d{1,2})\s+\d+|\d{3}\?)\s+"
        r"(Débil|Moderado|Fuerte|Extraordinario)",
        re.IGNORECASE,
    )
    events = [
        NinoEvent(
            start=date(int(y0), int(m0), 1),
            end=date(int(y1), int(m1), 1) if y1 else None,
            magnitude=_OFFICIAL_MAGNITUDE[mag.lower()],
        )
        for y0, m0, y1, m1, mag in pattern.findall(section)
    ]
    if not events:
        raise ValueError("No se encontraron eventos El Niño costero en la página")
    return events


def icen_magnitude(value: float) -> Magnitude:
    for threshold, magnitude in THRESHOLDS:
        if value >= threshold:
            return magnitude
    return "neutral"


def strongest(magnitudes: list[Magnitude]) -> Magnitude:
    """La magnitud más alta de la lista; neutral si está vacía."""
    return sorted(magnitudes, key=MAGNITUDES.index)[-1] if magnitudes else "neutral"


def weakest(a: Magnitude, b: Magnitude) -> Magnitude:
    return a if MAGNITUDES.index(a) <= MAGNITUDES.index(b) else b


def summer_months(year: int) -> list[date]:
    """Meses del verano que termina en `year`: diciembre de year-1 a abril de year."""
    return [date(year - 1 if m == 12 else year, m, 1) for m in SUMMER_MONTHS]


def classify_summers(icen: pd.Series, events: list[NinoEvent]) -> pd.DataFrame:
    """Un verano por fila, solo los completos dentro de la serie."""
    dates: list[date] = sorted(icen.index)
    last_month = dates[-1]
    first_year = dates[0].year + 1
    rows: list[dict[str, object]] = []
    for year in range(first_year, last_month.year + 1):
        months = summer_months(year)
        if months[-1] > last_month:
            break
        max_icen = float(icen.reindex(months).max())
        active = [e for e in events if any(e.active(m, last_month) for m in months)]
        official = strongest([e.magnitude for e in active])
        magnitude = weakest(icen_magnitude(max_icen), official)
        rows.append(
            {
                "summer": year,
                "max_icen": round(max_icen, 2),
                "official_event_magnitude": official if active else None,
                "magnitude": magnitude,
                "scenario": SCENARIO_BY_MAGNITUDE[magnitude],
            }
        )
    return pd.DataFrame(rows)


def base_probabilities(summers: pd.DataFrame, downloaded_on: date) -> pd.DataFrame:
    scenarios = [str(s) for s in summers["scenario"]]
    counts = {s: scenarios.count(s) for s in SCENARIOS}
    n = len(summers)
    period = f"veranos {summers['summer'].min()}-{summers['summer'].max()}"
    return pd.DataFrame(
        {
            "scenario": list(SCENARIOS),
            "probability": [round(counts[s] / n, 4) for s in SCENARIOS],
            "n_summers": [counts[s] for s in SCENARIOS],
            "total_summers": n,
            "period": period,
            "source": SOURCE,
            "downloaded_on": downloaded_on,
        }
    )


def fetch(url: str) -> str:
    if not url.startswith(("http://met.igp.gob.pe/", "https://met.igp.gob.pe/")):
        raise ValueError(f"URL inesperada: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "uwuntu-etl"})  # noqa: S310
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310  (dominio comprobado)
                return r.read().decode("utf-8", errors="replace")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")


def _latest_raw(pattern: str) -> Path:
    files = sorted((DATA_DIR / "raw").glob(pattern))
    if not files:
        raise SystemExit("No hay copia en data/raw/: corre el script sin --offline")
    return files[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL del ICEN: probabilidades base")
    parser.add_argument("--offline", action="store_true", help="usar la última copia de data/raw/")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    raw = DATA_DIR / "raw"
    if args.offline:
        icen_path = _latest_raw("icen_*.txt")
        downloaded_on = date.fromisoformat(icen_path.stem.removeprefix("icen_"))
        events_path = raw / f"icen_events_{downloaded_on.isoformat()}.html"
        icen_text, events_page = icen_path.read_text(), events_path.read_text()
    else:
        downloaded_on = datetime.now(tz=ZoneInfo("America/Lima")).date()
        logger.info("Descargando el ICEN y la lista de eventos del IGP")
        icen_text, events_page = fetch(ICEN_URL), fetch(EVENTS_URL)
        (raw / f"icen_{downloaded_on.isoformat()}.txt").write_text(icen_text)
        (raw / f"icen_events_{downloaded_on.isoformat()}.html").write_text(events_page)

    icen = parse_icen(icen_text)
    summers = classify_summers(icen, parse_events(events_page))
    probabilities = base_probabilities(summers, downloaded_on)

    out = DATA_DIR / "processed"
    monthly = icen.rename_axis("month").reset_index()
    monthly["source"] = SOURCE
    monthly["downloaded_on"] = downloaded_on
    monthly.to_parquet(out / "icen_monthly.parquet", index=False)
    summers.assign(source=SOURCE, downloaded_on=downloaded_on).to_parquet(
        out / "icen_summers.parquet", index=False
    )
    probabilities.to_parquet(out / "base_probabilities.parquet", index=False)
    logger.info("ICEN hasta %s; %d veranos clasificados", icen.index.max(), len(summers))
    for scenario, probability, n in zip(
        probabilities["scenario"],
        probabilities["probability"],
        probabilities["n_summers"],
        strict=True,
    ):
        logger.info("  %-13s %.3f (%d veranos)", scenario, probability, n)


if __name__ == "__main__":
    main()
