"""Temporada del negocio: meses del plazo y factores mensuales de ingreso.

Convención: la cuota t (t = 1..n) cae en el mes calendario start_month + (t − 1).
"""

from collections.abc import Sequence
from datetime import date

import numpy as np

from app.domain.contract import ClientProfile

# Peso que el cliente da a sus meses fuertes y flojos frente a un mes normal.
STRONG_MONTH_WEIGHT = 1.3
WEAK_MONTH_WEIGHT = 0.7
# Cuántos meses declarados hacen falta para que el cliente pese lo mismo que el giro.
K_CONFIDENCE = 4.0


def months_in_term(start_month: date, term_months: int) -> tuple[np.ndarray, list[str]]:
    """Índice de mes calendario (0 = enero) y etiqueta "YYYY-MM" de cada cuota."""
    if term_months <= 0:
        raise ValueError("El plazo debe ser de al menos un mes")
    base = start_month.year * 12 + (start_month.month - 1)
    if (base + term_months - 1) // 12 > 9999:
        raise ValueError("El plazo termina después del año 9999")
    absolute = base + np.arange(term_months)
    labels = [f"{a // 12:04d}-{a % 12 + 1:02d}" for a in absolute.tolist()]
    return absolute % 12, labels


def _indices(months: Sequence[int]) -> list[int]:
    out_of_range = [m for m in months if not 1 <= m <= 12]
    if out_of_range:
        raise ValueError(f"Meses fuera de rango (1..12): {out_of_range}")
    return [m - 1 for m in months]


def monthly_factors(profile: ClientProfile, business_seasonality: np.ndarray) -> np.ndarray:
    """12 factores de ingreso del negocio; promedio 1 en los meses con ingreso.

    Promedio ponderado entre la temporada del giro y lo que declaró el cliente:
    con pocos meses declarados pesa más el giro; con más, el cliente. Los
    no_income_months (ciclo productivo) quedan en cero, y el ingreso típico se
    interpreta como el promedio de los meses en que sí hay ingreso.
    """
    business_type = np.asarray(business_seasonality, dtype=float)
    if (
        business_type.shape != (12,)
        or not np.all(np.isfinite(business_type))
        or np.any(business_type < 0)
        or business_type.mean() <= 0
    ):
        raise ValueError(
            "La estacionalidad del giro debe tener 12 factores finitos, no negativos "
            "y de promedio positivo"
        )

    client = np.ones(12)
    client[_indices(profile.strong_months)] = STRONG_MONTH_WEIGHT
    client[_indices(profile.weak_months)] = WEAK_MONTH_WEIGHT

    n_declared = len(set(profile.strong_months) | set(profile.weak_months))
    w = n_declared / (n_declared + K_CONFIDENCE)
    f = (1 - w) * business_type / business_type.mean() + w * client / client.mean()

    f[_indices(profile.no_income_months)] = 0.0
    has_income = f > 0
    if not has_income.any():
        return f
    return f / f[has_income].mean()
