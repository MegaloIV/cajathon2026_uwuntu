"""En qué parte de su ciclo está el negocio: creciente, cima, declive o valle.

Entrevista sobre el ciclo del negocio (docs/entrevista-ciclo-negocio.md, decisión 2): lo
que evalúa el asesor hoy es un punto del ciclo del cliente. Para sustentar un cronograma
que no es igual cada mes, hay que decir dónde está el cliente y hacia dónde va.

Entra la curva de 12 factores del mes calendario que usa el motor (temporada del giro
combinada con lo que declaró el cliente, `domain/season.monthly_factors`); aquí solo se
clasifica cada mes, sin decidir nada de la cuota.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np

LIMA = ZoneInfo("America/Lima")

CyclePhase = Literal["rising", "peak", "falling", "valley", "flat"]

FLAT_AMPLITUDE = 0.10  # si la curva varía menos que esto (máx − mín), el negocio es parejo
BAND = 0.25  # cima: el cuarto superior del rango del cliente; valle: el inferior
HORIZON_MONTHS = 12
# Por debajo de esto, el mes de la evaluación cuenta como "sin ingreso": dividir entre un
# factor casi cero daría razones infinitas (y un JSON inválido).
MIN_INCOME_FACTOR = 1e-6

PHASE_LABELS: dict[CyclePhase, str] = {
    "rising": "creciente",
    "peak": "cima",
    "falling": "declive",
    "valley": "valle",
    "flat": "parejo",
}


@dataclass(frozen=True)
class CycleMonth:
    month: str  # "YYYY-MM"
    factor: float  # ingreso del mes / ingreso promedio de los meses con ingreso
    phase: CyclePhase
    # ingreso del mes / ingreso del mes de la evaluación; None si hoy no hay ingreso
    relative_to_evaluation: float | None


@dataclass(frozen=True)
class BusinessCycle:
    evaluation_month: str  # "YYYY-MM": cuándo se evalúa al cliente
    current_phase: CyclePhase
    amplitude: float  # máx − mín de los factores: qué tan marcada es la temporada
    months: list[CycleMonth]  # desde el mes de la evaluación, HORIZON_MONTHS meses


def phases(factors: np.ndarray) -> list[CyclePhase]:
    """Fase de cada mes calendario (índice 0 = enero) de una curva circular de 12 factores.

    Por nivel dentro del rango del propio cliente (más estable que buscar picos locales,
    que con los meses fuertes y flojos declarados salen por todos lados):
    - cima: el cuarto superior del rango (BAND);
    - valle: el cuarto inferior (incluye los meses sin ingreso);
    - creciente o declive: en medio, según el mes siguiente sea mayor o menor que el anterior;
    - parejo: toda la curva varía menos que FLAT_AMPLITUDE.
    """
    f = _curve(factors)
    if float(np.ptp(f)) < FLAT_AMPLITUDE:
        return ["flat"] * 12
    level = (f - f.min()) / float(np.ptp(f))  # 0 = el peor mes del cliente, 1 = el mejor
    out: list[CyclePhase] = []
    for m in range(12):
        if level[m] >= 1 - BAND:
            out.append("peak")
        elif level[m] <= BAND:
            out.append("valley")
        elif f[(m + 1) % 12] > f[(m - 1) % 12]:
            out.append("rising")
        else:
            out.append("falling")
    return out


def _curve(factors: np.ndarray) -> np.ndarray:
    """La curva como 12 factores finitos y no negativos; `ValueError` si no lo es."""
    try:
        f = np.asarray(factors, dtype=float)
    except (TypeError, ValueError) as e:
        raise ValueError("La curva del ciclo debe tener 12 factores numéricos") from e
    if f.shape != (12,):
        raise ValueError("La curva del ciclo debe tener 12 factores")
    if not np.all(np.isfinite(f)):
        raise ValueError("La curva del ciclo tiene factores no finitos (NaN o infinito)")
    if np.any(f < 0):
        raise ValueError("La curva del ciclo tiene factores negativos")
    return f


def _relative(factor: float, today: float) -> float | None:
    """Ingreso del mes / ingreso de hoy; None si hoy no hay ingreso o la razón no es finita."""
    if today < MIN_INCOME_FACTOR:
        return None
    ratio = factor / today
    return round(ratio, 3) if math.isfinite(ratio) else None


def business_cycle(factors: np.ndarray, evaluation: date) -> BusinessCycle:
    """La curva del cliente desde el mes de la evaluación, con la fase de cada mes."""
    f = _curve(factors)
    labels = phases(f)
    base = evaluation.year * 12 + evaluation.month - 1
    today = float(f[evaluation.month - 1])
    months: list[CycleMonth] = []
    for k in range(HORIZON_MONTHS):
        year, month0 = divmod(base + k, 12)
        factor = float(f[month0])
        months.append(
            CycleMonth(
                month=f"{year:04d}-{month0 + 1:02d}",
                factor=round(factor, 3),
                phase=labels[month0],
                relative_to_evaluation=_relative(factor, today),
            )
        )
    return BusinessCycle(
        evaluation_month=months[0].month,
        current_phase=labels[evaluation.month - 1],
        amplitude=round(float(np.ptp(f)), 3),
        months=months,
    )


def today_in_lima() -> date:
    """La fecha de hoy en la zona horaria de Lima."""
    return datetime.now(tz=LIMA).date()


def evaluation_date(evaluation_month: int | None, today: date) -> date:
    """Fecha de la evaluación: hoy, o la ocurrencia más reciente del mes que no pase de hoy.

    Con `evaluation_month` None, es `today`. Con un mes (1..12), es el día 1 de ese mes en
    el año actual, o en el anterior si ese mes todavía no llega (hoy diciembre de 2026: el
    mes 11 es noviembre de 2026 y el mes 12, diciembre de 2026; hoy enero de 2027, el 12 es
    diciembre de 2026). Para el mes de hoy se devuelve hoy.
    """
    if evaluation_month is None:
        return today
    if not 1 <= evaluation_month <= 12:
        raise ValueError(f"evaluation_month fuera de 1..12: {evaluation_month}")
    if evaluation_month == today.month:
        return today
    year = today.year if evaluation_month < today.month else today.year - 1
    return date(year, evaluation_month, 1)
