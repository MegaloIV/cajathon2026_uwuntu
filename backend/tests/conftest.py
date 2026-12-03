"""Fixtures compartidas: un DataContext sintético para trabajar sin los datos reales.

Giros con temporadas distintas (agrícola, manufactura, comercio de campaña,
turismo de playa) y zonas con exposición alta y baja. Los valores son
ilustrativos; los reales los arma la API con SUNAT, BCRP, CENEPRED e ICEN.
"""

from datetime import date

import numpy as np
import pytest

from app.domain.contract import ClientProfile, DataContext, LoanRequest, Parameters


def _normalize(factors: list[float]) -> np.ndarray:
    arr = np.asarray(factors, dtype=float)
    return arr / arr.mean()


# Índice 0 = enero.
SEASONALITY = {
    # palta: cosecha de marzo a junio, poco ingreso el resto del año
    "agriculture": _normalize([0.6, 0.6, 1.4, 1.8, 1.8, 1.4, 0.8, 0.6, 0.6, 0.8, 1.0, 0.6]),
    # calzado: campaña escolar y Navidad
    "footwear": _normalize([1.4, 1.5, 1.3, 0.8, 1.0, 0.7, 0.9, 0.7, 0.7, 0.8, 1.0, 1.4]),
    # comercio: Día de la Madre, Fiestas Patrias y Navidad
    "seasonal_retail": _normalize([0.9, 0.8, 0.9, 0.8, 1.1, 0.8, 1.4, 0.9, 0.8, 0.9, 1.1, 1.6]),
    # turismo de playa: verano
    "beach_tourism": _normalize([1.8, 1.9, 1.4, 0.8, 0.6, 0.5, 0.9, 0.7, 0.5, 0.6, 0.8, 1.5]),
}

ZONE_EXPOSURE = {
    "el_porvenir": 0.8,
    "florencia_de_mora": 0.6,
    "la_esperanza": 0.3,
    "trujillo_cercado": 0.1,
}

# Temporada de lluvias en el norte: noviembre a abril.
_RAIN_PATTERN = np.array([0.6, 0.7, 0.7, 0.5, 0.1, 0.0, 0.0, 0.0, 0.0, 0.05, 0.2, 0.4])

SHOCK = {
    "normal": {
        "agriculture": 0.0,
        "footwear": 0.0,
        "seasonal_retail": 0.0,
        "beach_tourism": 0.0,
    },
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

BASE_PROBABILITIES = {
    "normal": 0.60,
    "heavy_rains": 0.25,
    "strong_nino": 0.10,
    "extreme_nino": 0.05,
}

ENFEN_ADJUSTMENT = {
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


@pytest.fixture
def ctx() -> DataContext:
    return DataContext(
        seasonality=dict(SEASONALITY),
        zone_exposure=dict(ZONE_EXPOSURE),
        supplier_business_type={business_type: business_type for business_type in SEASONALITY},
        shock={sc: dict(v) for sc, v in SHOCK.items()},
        zone_monthly_risk={z: _RAIN_PATTERN * e for z, e in ZONE_EXPOSURE.items()},
        base_probabilities=dict(BASE_PROBABILITIES),
        enfen_adjustment={st: dict(v) for st, v in ENFEN_ADJUSTMENT.items()},
    )


@pytest.fixture
def parameters() -> Parameters:
    # Mismos supuestos que .env.equipo hasta que la Caja los defina.
    return Parameters(
        late_epsilon=0.10,
        surplus_alpha=0.60,
        capacity_beta=0.30,
        zone_alert_threshold=0.30,
        total_cost_cap=0.05,
        seed=2026,
    )


@pytest.fixture
def shoemaker_request() -> LoanRequest:
    """Caso de la demo: taller de calzado en El Porvenir."""
    return LoanRequest(
        business_type="footwear",
        zone="el_porvenir",
        amount=15_000.0,
        term_months=12,
        annual_rate=0.35,
        start_month=date(2027, 1, 1),
        profile=ClientProfile(
            strong_months=[1, 2, 3, 12],
            weak_months=[6, 8, 9],
            no_income_months=[],
            typical_monthly_income=6_000.0,
            fixed_expenses=2_500.0,
        ),
    )
