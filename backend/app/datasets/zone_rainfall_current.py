"""Lluvia de la temporada en curso por zona: la señal "impacto confirmado por lluvia".

Lee `zone_rainfall_current` (`scripts/zone_rainfall_current.py`) con `read_table` (primero
`data/processed/`, después `data/fallback/`): una fila por zona y mes de la temporada con
`zone`, `season` (`2026-2027`), `year`, `month`, `rain_mm`, `climatology_mm`,
`ratio_to_climatology`, `season_ratio_to_date`, `cumulative_ratio` (desde enero; nulo antes),
`threshold`, `confirmed`, `arid_coast` y `product` (`final` o `preliminary`).

Es una señal informativa para el asesor y para planificación: no entra a las cuotas, a la
P(atraso) ni a la oferta del plan B. Sin tabla, el diccionario queda vacío y la API sigue igual.
Las filas con datos faltantes, negativos o inconsistentes (`confirmed` sin que el acumulado
llegue al umbral) se descartan y se avisan en `notices`.
"""

import logging
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.datasets.context import read_table
from app.datasets.validation import (
    as_float,
    as_text,
    month,
    number,
    text,
    unique_rows,
    valid_rows,
    warn,
)

logger = logging.getLogger(__name__)

TABLE = "zone_rainfall_current"
PRODUCTS = ("final", "preliminary")
SEASON = re.compile(r"^(\d{4})-(\d{4})$")
NO_CUMULATIVE = -1.0  # centinela de `cumulative_ratio` nulo (la validación no admite nulos)
COLUMNS = (
    text("zone"),
    text("season"),
    number("year", ge=2000, le=2100),
    month(),
    number("rain_mm", ge=0),
    number("ratio_to_climatology", ge=0),
    number("season_ratio_to_date", ge=0),
    number("cumulative_ratio", ge=0, default=NO_CUMULATIVE),
    number("threshold", gt=0),
    number("confirmed", ge=0, le=1),
    number("arid_coast", ge=0, le=1, default=0.0),
    text("product", PRODUCTS),
)


@dataclass(frozen=True)
class RainConfirmation:
    """Lluvia de la temporada de una zona frente a lo normal, hasta el último mes disponible."""

    zone: str
    season: str  # "2026-2027": de noviembre de 2026 a abril de 2027
    last_month: str  # "YYYY-MM" del último mes con dato
    season_ratio_to_date: float  # lluvia ÷ lo normal, acumulada desde noviembre
    cumulative_ratio: float | None  # lo mismo desde enero; None antes de enero
    threshold: float  # 2.0 en la costa árida, 1.75 en el resto
    confirmed: bool  # al cierre de febrero, marzo o abril el acumulado llegó al umbral
    confirmed_month: str | None  # primer cierre que lo logró
    product: str  # "final" o "preliminary": el producto CHIRPS del último mes
    arid_coast: bool  # en la costa árida CHIRPS subestima los cocientes: señal relativa


def current_season(today: date) -> str:
    """Temporada de noviembre a abril a la que pertenece `today` (de mayo a octubre, la última)."""
    start = today.year if today.month >= 11 else today.year - 1
    return f"{start}-{start + 1}"


def _flag(value: object) -> float:
    """1.0 o 0.0 si la celda es un booleano o un 0/1 claro; NaN si no (la fila se descarta)."""
    if isinstance(value, bool | np.bool_):
        return 1.0 if value else 0.0
    number_ = as_float(value)
    return number_ if number_ in (0.0, 1.0) else math.nan


def _valid_season(label: str) -> bool:
    found = SEASON.match(label)
    return found is not None and int(found.group(2)) == int(found.group(1)) + 1


def _clean(table: pd.DataFrame, issues: list[str]) -> pd.DataFrame | None:
    """Filas válidas y consistentes de la tabla; None si no se puede usar."""
    flags = table.assign(
        **{c: table[c].map(_flag) for c in ("confirmed", "arid_coast") if c in table.columns}
    )
    rows = valid_rows(flags, TABLE, COLUMNS, issues)
    if rows is None:
        return None
    rows = unique_rows(rows, ["zone", "season", "year", "month"], TABLE, issues)
    cumulative = rows["cumulative_ratio"].astype(float)
    reached = cumulative >= rows["threshold"].astype(float)
    consistent = np.asarray((rows["confirmed"].astype(float) == 0.0) | reached, dtype=bool)
    valid = consistent & np.asarray(rows["season"].map(_valid_season), dtype=bool)
    if not valid.all():
        warn(
            issues,
            f"La tabla {TABLE} tiene {int((~valid).sum())} filas inconsistentes (temporada mal "
            "escrita o confirmación sin llegar al umbral), que no se usan.",
        )
    return rows.loc[valid].reset_index(drop=True)


def _summary(zone: str, rows: pd.DataFrame) -> RainConfirmation:
    """Resumen de una zona: su último mes y el primer cierre confirmado."""
    ordered = rows.assign(
        order=rows["year"].astype(int) * 12 + rows["month"].astype(int)
    ).sort_values("order")
    last = ordered.iloc[-1]
    confirmed = ordered[ordered["confirmed"].astype(float) == 1.0]
    cumulative = float(last["cumulative_ratio"])
    return RainConfirmation(
        zone=zone,
        season=str(last["season"]),
        last_month=f"{int(last['year']):04d}-{int(last['month']):02d}",
        season_ratio_to_date=round(float(last["season_ratio_to_date"]), 3),
        cumulative_ratio=None if cumulative < 0 else round(cumulative, 3),
        threshold=float(last["threshold"]),
        confirmed=not confirmed.empty,
        confirmed_month=(
            f"{int(confirmed.iloc[0]['year']):04d}-{int(confirmed.iloc[0]['month']):02d}"
            if not confirmed.empty
            else None
        ),
        product=str(last["product"]),
        arid_coast=bool(float(last["arid_coast"])),
    )


def load_zone_rainfall_current(data_dir: Path) -> tuple[dict[str, RainConfirmation], list[str]]:
    """Zona → su lluvia de la temporada más reciente, y avisos; vacío si no hay tabla."""
    issues: list[str] = []
    table = read_table(data_dir, TABLE, issues)
    if table is None:
        logger.info("Falta %s: no hay señal de lluvia de la temporada", TABLE)
        return {}, issues
    rows = _clean(table, issues)
    if rows is None or rows.empty:
        return {}, issues
    latest = max(rows["season"].map(str))
    rows = rows[rows["season"] == latest]
    out: dict[str, RainConfirmation] = {}
    for zone, group in rows.groupby("zone", sort=True):
        name = as_text(zone)
        if name is not None:
            out[name] = _summary(name, pd.DataFrame(group))
    logger.info(
        "Lluvia de la temporada %s: %d zonas, %d con impacto confirmado",
        latest,
        len(out),
        sum(r.confirmed for r in out.values()),
    )
    return out, issues


def rain_for(
    signals: Mapping[str, RainConfirmation], zone: str, today: date
) -> RainConfirmation | None:
    """La señal de la zona, solo si es de la temporada de hoy (la de otra temporada no vale)."""
    signal = signals.get(zone)
    return signal if signal is not None and signal.season == current_season(today) else None
