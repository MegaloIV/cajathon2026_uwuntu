"""Temporada del negocio: meses del plazo y factores mensuales de ingreso.

Convención: la cuota t (t = 1..n) cae en el mes calendario start_month + (t − 1).
"""

from collections.abc import Sequence
from datetime import date

import numpy as np

from app.domain.contract import ClientProfile, DataContext, ZoneSeason

# Peso que el cliente da a sus meses fuertes y flojos frente a un mes normal.
STRONG_MONTH_WEIGHT = 1.3
WEAK_MONTH_WEIGHT = 0.7
# Cuántos meses declarados hacen falta para que el cliente pese lo mismo que el giro.
K_CONFIDENCE = 4.0

# Supuestos sin fuente (a validar con la Caja): cuánto pesa la temporada de la zona.
# Tope del peso de la zona: la temporada del giro sigue mandando al menos la mitad.
ZONE_MAX_WEIGHT = 0.5
# HHI desde el cual la zona se considera dominada por una sola actividad (mezcla de
# 4 giros parejos); por debajo, el peso baja en proporción.
ZONE_HHI_REF = 0.25
# Amplitud (máx − mín de la temporada con promedio 1) desde la cual la estacionalidad
# de la zona es marcada; por debajo, el peso baja en proporción.
ZONE_AMPLITUDE_REF = 0.5
# Solo los sectores productivos con ciclo de siembra, cosecha o veda arrastran a la
# zona entera; en comercio o construcción la temporada de la zona no ordena el ingreso.
SEASONAL_SECTORS = frozenset({"agriculture", "agroexport", "fishing", "livestock"})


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


def _valid_season(season: np.ndarray) -> bool:
    return (
        season.shape == (12,)
        and bool(np.all(np.isfinite(season)))
        and not bool(np.any(season < 0))
        and float(season.mean()) > 0
    )


def zone_season_weight(zone: ZoneSeason | None) -> float:
    """Peso (0..ZONE_MAX_WEIGHT) de la temporada de la actividad principal de la zona.

    Solo pesa si la zona es confiable y su sector principal es productivo y estacional;
    crece con la concentración (HHI) y la amplitud de su temporada. Con datos de la
    zona ausentes o inválidos devuelve 0; nunca lanza error.
    """
    if zone is None or not zone.reliable or zone.main_sector not in SEASONAL_SECTORS:
        return 0.0
    try:
        season = np.asarray(zone.seasonality, dtype=float)
        hhi = float(zone.hhi)
    except (TypeError, ValueError):
        return 0.0
    if not _valid_season(season) or not np.isfinite(hhi) or hhi <= 0:
        return 0.0
    normalized = season / season.mean()
    amplitude = float(normalized.max() - normalized.min())
    return ZONE_MAX_WEIGHT * min(1.0, hhi / ZONE_HHI_REF) * min(1.0, amplitude / ZONE_AMPLITUDE_REF)


def client_seasonality(business_type: str, zone: str, ctx: DataContext) -> np.ndarray:
    """Temporada del giro mezclada con la de la actividad principal de la zona.

    (1 − w)·giro + w·zona, ambas con promedio 1; con w = 0 es la del giro.
    """
    business = np.asarray(ctx.seasonality[business_type], dtype=float)
    zone_season = ctx.zone_season.get(zone)
    w = zone_season_weight(zone_season)
    if w == 0.0 or zone_season is None or not _valid_season(business):
        return business
    zone_factors = np.asarray(zone_season.seasonality, dtype=float)
    return (1 - w) * business / business.mean() + w * zone_factors / zone_factors.mean()


def income_scale(profile: ClientProfile, factors: np.ndarray) -> float:
    """Ingreso de un mes de factor 1, a partir del ingreso típico declarado.

    Sin evaluation_month, el ingreso típico es el promedio de los meses con ingreso.
    Con él, es el ingreso de ese mes: se divide por el factor del mes evaluado.
    """
    if profile.evaluation_month is None:
        return profile.typical_monthly_income
    factor = float(factors[_indices([profile.evaluation_month])[0]])
    if factor < 1e-9:
        raise ValueError(
            f"El mes evaluado ({profile.evaluation_month}) no tiene ingreso del negocio: "
            "no se puede anclar el ingreso típico a ese mes"
        )
    return profile.typical_monthly_income / factor
