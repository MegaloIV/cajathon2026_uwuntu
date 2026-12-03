"""Validación de las tablas que se cargan al arrancar (ETL y respaldo).

Regla 9: la API nunca deja de arrancar por un archivo malo. Cada tabla se revisa antes de
usarla: si le faltan columnas no se usa (y se cae al supuesto por defecto); si tiene filas
con datos faltantes, no numéricos, infinitos o fuera de rango, esas filas se descartan. Cada
problema se registra en el log y se devuelve como un aviso en español para `notices`.
"""

import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MONTHS = tuple(range(1, 13))
ROUNDING = 1e-9  # tolerancia en los bordes de un rango


def as_float(value: object) -> float:
    """Número de una celda; NaN si falta o no es un número (los booleanos no cuentan)."""
    if value is None or isinstance(value, bool):
        return math.nan
    try:
        return float(value)  # pyright: ignore[reportArgumentType]
    except (TypeError, ValueError):
        return math.nan


def as_text(value: object) -> str | None:
    """Texto sin espacios de una celda; None si falta (None, NaN o vacío)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if value is pd.NA or value is pd.NaT:
        return None
    text = str(value).strip()
    return text or None


@dataclass(frozen=True)
class Column:
    """Una columna obligatoria y la regla que debe cumplir cada celda."""

    name: str
    kind: Literal["number", "text", "month"] = "number"
    ge: float = -math.inf  # mínimo permitido (inclusive)
    le: float = math.inf  # máximo permitido (inclusive)
    gt: float | None = None  # mínimo exclusivo, si lo hay
    choices: tuple[str, ...] | None = None  # valores permitidos de un texto
    # Columna opcional: si falta la columna o la celda no cumple, se usa este valor.
    default: object | None = None

    def clean(self, value: object) -> object | None:
        """El valor limpio, o None si la celda no cumple la regla."""
        if self.kind == "text":
            text = as_text(value)
            if text is None or (self.choices is not None and text not in self.choices):
                return None
            return text
        number = as_float(value)
        if not math.isfinite(number):
            return None
        # Un error de redondeo del ETL (1.0000000001) se acerca al borde en vez de descartar
        # la fila: si no, una zona de exposición 1 quedaría con el supuesto por defecto.
        if self.ge - ROUNDING <= number < self.ge or self.le < number <= self.le + ROUNDING:
            number = min(max(number, self.ge), self.le)
        if number < self.ge or number > self.le:
            return None
        if self.gt is not None and number <= self.gt:
            return None
        if self.kind == "month":
            return int(number) if number.is_integer() and int(number) in MONTHS else None
        return number


def text(name: str, choices: Sequence[str] | None = None) -> Column:
    """Columna de texto no vacío (opcionalmente, de una lista cerrada)."""
    return Column(name, "text", choices=tuple(choices) if choices is not None else None)


def number(
    name: str,
    *,
    ge: float = -math.inf,
    le: float = math.inf,
    gt: float | None = None,
    default: float | None = None,
) -> Column:
    """Columna numérica finita dentro de un rango (opcional si tiene `default`)."""
    return Column(name, "number", ge=ge, le=le, gt=gt, default=default)


def month(name: str = "month") -> Column:
    """Columna con el mes del año, entero de 1 a 12."""
    return Column(name, "month")


def warn(issues: list[str], message: str) -> None:
    """Registra un problema de datos en el log y lo guarda como aviso."""
    logger.warning("%s", message)
    issues.append(message)


def valid_rows(
    table: pd.DataFrame | None, name: str, columns: Sequence[Column], issues: list[str]
) -> pd.DataFrame | None:
    """Solo las columnas pedidas y las filas que cumplen todas las reglas.

    None si no hay tabla o le faltan columnas (el que llama usa su supuesto por defecto).
    """
    if table is None:
        return None
    missing = [c.name for c in columns if c.name not in table.columns and c.default is None]
    if missing:
        warn(issues, f"La tabla {name} no tiene las columnas {', '.join(missing)}: no se usa.")
        return None
    cleaned = {c.name: _clean_column(table, c) for c in columns}
    out = pd.DataFrame(cleaned, columns=[c.name for c in columns], dtype=object)
    valid = out.notna().all(axis=1)
    dropped = int((~valid).sum())
    if dropped:
        warn(
            issues,
            f"La tabla {name} tiene {dropped} filas con datos faltantes o fuera de rango, que "
            "no se usan.",
        )
    return out.loc[valid].reset_index(drop=True)


def _clean_column(table: pd.DataFrame, column: Column) -> list[object | None]:
    if column.name not in table.columns:
        return [column.default] * len(table)
    values = [column.clean(v) for v in table[column.name].tolist()]
    if column.default is None:
        return values
    return [column.default if v is None else v for v in values]


def unique_rows(
    table: pd.DataFrame, keys: Sequence[str], name: str, issues: list[str]
) -> pd.DataFrame:
    """Deja la primera fila de cada clave y avisa de las repetidas."""
    repeated = table.duplicated(subset=list(keys), keep="first")
    if repeated.any():
        warn(
            issues,
            f"La tabla {name} tiene {int(repeated.sum())} filas repetidas "
            f"({', '.join(keys)}): se usa la primera.",
        )
    return table.loc[~repeated].reset_index(drop=True)


def full_years(
    table: pd.DataFrame,
    key: str,
    value: str,
    name: str,
    issues: list[str],
    accept: Callable[[list[float]], bool] = lambda _values: True,
) -> dict[str, list[float]]:
    """Clave → sus 12 valores de enero a diciembre; se ignoran las que no tienen 12 meses.

    `accept` decide si la serie completa sirve (p. ej., que se pueda normalizar).
    """
    out: dict[str, list[float]] = {}
    incomplete: list[str] = []
    for k, rows in table.groupby(key, sort=False):
        ordered = rows.sort_values("month")
        values = [float(v) for v in ordered[value]]
        if [int(m) for m in ordered["month"]] != list(MONTHS) or not accept(values):
            incomplete.append(str(k))
            continue
        out[str(k)] = values
    if incomplete:
        shown = ", ".join(incomplete[:10]) + (" …" if len(incomplete) > 10 else "")
        warn(
            issues,
            f"La tabla {name} no tiene los 12 meses (uno por mes) de {len(incomplete)} "
            f"claves, que no se usan: {shown}.",
        )
    return out


def normalized_factors(factors: Sequence[float]) -> np.ndarray | None:
    """12 factores llevados a promedio 1; None si no se puede (desborde, ceros, no finitos)."""
    arr = np.asarray(factors, dtype=float)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        out = arr / arr.mean()
    if arr.shape != (12,) or not np.all(np.isfinite(out)) or not np.all(out > 0):
        return None
    return out
