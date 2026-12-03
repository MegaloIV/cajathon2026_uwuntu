"""Fixtures compartidas: un ContextoDatos sintético para trabajar sin los datos reales.

Giros con temporadas distintas (agrícola, manufactura, comercio de campaña,
turismo de playa) y zonas con exposición alta y baja. Los valores son
ilustrativos; los reales los arma la API con SUNAT, BCRP, CENEPRED e ICEN.
"""

from datetime import date

import numpy as np
import pytest

from app.domain.tipos import ContextoDatos, Parametros, PerfilCliente, Solicitud


def _normalizar(factores: list[float]) -> np.ndarray:
    arr = np.asarray(factores, dtype=float)
    return arr / arr.mean()


# Índice 0 = enero.
ESTACIONALIDAD = {
    # palta: cosecha de marzo a junio, poco ingreso el resto del año
    "agricultura": _normalizar([0.6, 0.6, 1.4, 1.8, 1.8, 1.4, 0.8, 0.6, 0.6, 0.8, 1.0, 0.6]),
    # calzado: campaña escolar y Navidad
    "calzado": _normalizar([1.4, 1.5, 1.3, 0.8, 1.0, 0.7, 0.9, 0.7, 0.7, 0.8, 1.0, 1.4]),
    # comercio: Día de la Madre, Fiestas Patrias y Navidad
    "comercio_campana": _normalizar([0.9, 0.8, 0.9, 0.8, 1.1, 0.8, 1.4, 0.9, 0.8, 0.9, 1.1, 1.6]),
    # turismo de playa: verano
    "turismo_playa": _normalizar([1.8, 1.9, 1.4, 0.8, 0.6, 0.5, 0.9, 0.7, 0.5, 0.6, 0.8, 1.5]),
}

EXPOSICION_ZONA = {
    "el_porvenir": 0.8,
    "florencia_de_mora": 0.6,
    "la_esperanza": 0.3,
    "trujillo_cercado": 0.1,
}

# Temporada de lluvias en el norte: noviembre a abril.
_PATRON_LLUVIAS = np.array([0.6, 0.7, 0.7, 0.5, 0.1, 0.0, 0.0, 0.0, 0.0, 0.05, 0.2, 0.4])

GOLPE = {
    "normal": {
        "agricultura": 0.0,
        "calzado": 0.0,
        "comercio_campana": 0.0,
        "turismo_playa": 0.0,
    },
    "lluvias_fuertes": {
        "agricultura": 0.15,
        "calzado": 0.20,
        "comercio_campana": 0.15,
        "turismo_playa": 0.30,
    },
    "nino_fuerte": {
        "agricultura": 0.35,
        "calzado": 0.40,
        "comercio_campana": 0.30,
        "turismo_playa": 0.50,
    },
    "nino_extraordinario": {
        "agricultura": 0.55,
        "calzado": 0.60,
        "comercio_campana": 0.50,
        "turismo_playa": 0.70,
    },
}

PROB_BASE = {
    "normal": 0.60,
    "lluvias_fuertes": 0.25,
    "nino_fuerte": 0.10,
    "nino_extraordinario": 0.05,
}

AJUSTE_ENFEN = {
    "no_activo": {
        "normal": 1.0,
        "lluvias_fuertes": 1.0,
        "nino_fuerte": 1.0,
        "nino_extraordinario": 1.0,
    },
    "vigilancia": {
        "normal": 0.8,
        "lluvias_fuertes": 1.2,
        "nino_fuerte": 1.5,
        "nino_extraordinario": 1.5,
    },
    "alerta": {
        "normal": 0.4,
        "lluvias_fuertes": 1.5,
        "nino_fuerte": 3.0,
        "nino_extraordinario": 4.0,
    },
}


@pytest.fixture
def ctx() -> ContextoDatos:
    return ContextoDatos(
        estacionalidad=dict(ESTACIONALIDAD),
        exposicion_zona=dict(EXPOSICION_ZONA),
        rubro_proveedor={giro: giro for giro in ESTACIONALIDAD},
        golpe={esc: dict(v) for esc, v in GOLPE.items()},
        riesgo_zona_mes={z: _PATRON_LLUVIAS * e for z, e in EXPOSICION_ZONA.items()},
        prob_base=dict(PROB_BASE),
        ajuste_enfen={est: dict(v) for est, v in AJUSTE_ENFEN.items()},
    )


@pytest.fixture
def parametros() -> Parametros:
    # Mismos supuestos que .env.equipo hasta que la Caja los defina.
    return Parametros(
        epsilon_atraso=0.10,
        alfa_excedente=0.60,
        beta_capacidad=0.30,
        umbral_alerta_zona=0.30,
        tope_costo_total=0.05,
        seed=2026,
    )


@pytest.fixture
def solicitud_zapatero() -> Solicitud:
    """Caso de la demo: taller de calzado en El Porvenir."""
    return Solicitud(
        giro="calzado",
        zona="el_porvenir",
        monto=15_000.0,
        plazo_meses=12,
        tea=0.35,
        mes_inicio=date(2027, 1, 1),
        perfil=PerfilCliente(
            meses_fuertes=[1, 2, 3, 12],
            meses_flojos=[6, 8, 9],
            meses_sin_ingreso=[],
            ingreso_mensual_tipico=6_000.0,
            gastos_fijos=2_500.0,
        ),
    )
