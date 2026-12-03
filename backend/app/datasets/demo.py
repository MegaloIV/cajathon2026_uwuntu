"""Datos de demostración (sintéticos) mientras no estén los datos reales.

Arma un `DataContext` con los mismos giros y zonas que la fixture de los tests, para
que la API devuelva respuestas coherentes con el motor real. Se reemplaza por
`app/datasets/context.py` (DuckDB + Supabase) en el bloque 1. Ningún valor de este
módulo es real: las respuestas que lo usan lo avisan en `notices`.
"""

from dataclasses import dataclass
from datetime import date

import numpy as np

from app.domain.contract import AlertLevel, DataContext, EnfenStatus

DEMO_NOTICE = "Datos de demostración: el contexto (giros, zonas, riesgos) aún es sintético."


def _normalize(factors: list[float]) -> np.ndarray:
    arr = np.asarray(factors, dtype=float)
    return arr / arr.mean()


@dataclass(frozen=True)
class DemoBusinessType:
    id: str
    name: str
    sector: str
    seasonality: list[float]  # índice 0 = enero


@dataclass(frozen=True)
class DemoZone:
    id: str
    name: str
    province: str
    region: str
    exposure: float  # 0..1
    lon: float  # centro aproximado del distrito
    lat: float
    active_companies: int
    portfolio_balance: float  # soles


BUSINESS_TYPES: tuple[DemoBusinessType, ...] = (
    DemoBusinessType(
        "agriculture",
        "Agricultura (palta)",
        "agriculture",
        [0.6, 0.6, 1.4, 1.8, 1.8, 1.4, 0.8, 0.6, 0.6, 0.8, 1.0, 0.6],
    ),
    DemoBusinessType(
        "footwear",
        "Fabricación de calzado",
        "manufacturing",
        [1.4, 1.5, 1.3, 0.8, 1.0, 0.7, 0.9, 0.7, 0.7, 0.8, 1.0, 1.4],
    ),
    DemoBusinessType(
        "seasonal_retail",
        "Comercio de campaña",
        "retail",
        [0.9, 0.8, 0.9, 0.8, 1.1, 0.8, 1.4, 0.9, 0.8, 0.9, 1.1, 1.6],
    ),
    DemoBusinessType(
        "beach_tourism",
        "Turismo de playa",
        "services",
        [1.8, 1.9, 1.4, 0.8, 0.6, 0.5, 0.9, 0.7, 0.5, 0.6, 0.8, 1.5],
    ),
)

ZONES: tuple[DemoZone, ...] = (
    DemoZone(
        "el_porvenir",
        "El Porvenir",
        "Trujillo",
        "La Libertad",
        0.8,
        -79.0006,
        -8.0817,
        5200,
        2_400_000.0,
    ),
    DemoZone(
        "florencia_de_mora",
        "Florencia de Mora",
        "Trujillo",
        "La Libertad",
        0.6,
        -79.0247,
        -8.0797,
        1800,
        900_000.0,
    ),
    DemoZone(
        "la_esperanza",
        "La Esperanza",
        "Trujillo",
        "La Libertad",
        0.3,
        -79.0458,
        -8.0775,
        6100,
        3_100_000.0,
    ),
    DemoZone(
        "trujillo_cercado",
        "Trujillo (cercado)",
        "Trujillo",
        "La Libertad",
        0.1,
        -79.0300,
        -8.1116,
        14500,
        5_600_000.0,
    ),
)

# Temporada de lluvias en el norte: noviembre a abril (índice 0 = enero).
_RAIN_PATTERN = np.array([0.6, 0.7, 0.7, 0.5, 0.1, 0.0, 0.0, 0.0, 0.0, 0.05, 0.2, 0.4])

_SHOCK = {
    "normal": {"agriculture": 0.0, "footwear": 0.0, "seasonal_retail": 0.0, "beach_tourism": 0.0},
    "heavy_rains": {
        "agriculture": 0.15,
        "footwear": 0.20,
        "seasonal_retail": 0.15,
        "beach_tourism": 0.30,
    },
    "strong_nino": {
        "agriculture": 0.35,
        "footwear": 0.40,
        "seasonal_retail": 0.30,
        "beach_tourism": 0.50,
    },
    "extreme_nino": {
        "agriculture": 0.55,
        "footwear": 0.60,
        "seasonal_retail": 0.50,
        "beach_tourism": 0.70,
    },
}

_BASE_PROBABILITIES = {
    "normal": 0.60,
    "heavy_rains": 0.25,
    "strong_nino": 0.10,
    "extreme_nino": 0.05,
}

_ENFEN_ADJUSTMENT = {
    "inactive": {
        "normal": 1.0,
        "heavy_rains": 1.0,
        "strong_nino": 1.0,
        "extreme_nino": 1.0,
    },
    "watch": {
        "normal": 0.8,
        "heavy_rains": 1.2,
        "strong_nino": 1.5,
        "extreme_nino": 1.5,
    },
    "alert": {
        "normal": 0.4,
        "heavy_rains": 1.5,
        "strong_nino": 3.0,
        "extreme_nino": 4.0,
    },
}

INITIAL_ENFEN_STATUS: EnfenStatus = "watch"
INITIAL_STATUS_DATE = date(2026, 11, 28)
INITIAL_STATUS_SOURCE = "Comunicado oficial ENFEN (valor de demostración)"


def demo_context() -> DataContext:
    """DataContext sintético con los giros y zonas de demostración."""
    exposure = {z.id: z.exposure for z in ZONES}
    return DataContext(
        seasonality={g.id: _normalize(g.seasonality) for g in BUSINESS_TYPES},
        zone_exposure=exposure,
        supplier_business_type={g.id: g.id for g in BUSINESS_TYPES},
        shock={sc: dict(v) for sc, v in _SHOCK.items()},
        zone_monthly_risk={z: _RAIN_PATTERN * e for z, e in exposure.items()},
        base_probabilities=dict(_BASE_PROBABILITIES),
        enfen_adjustment={st: dict(v) for st, v in _ENFEN_ADJUSTMENT.items()},
    )


def risk_level(exposure: float) -> AlertLevel:
    """Nivel de riesgo de una zona según su exposición (0..1)."""
    if exposure >= 0.6:
        return "high"
    if exposure >= 0.3:
        return "medium"
    return "low"


def zone_by_id(zone_id: str) -> DemoZone | None:
    return next((z for z in ZONES if z.id == zone_id), None)
