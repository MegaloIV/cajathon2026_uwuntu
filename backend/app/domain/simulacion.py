"""Monte Carlo del excedente del hogar, vectorizado.

Los mismos números aleatorios se usan en todos los escenarios: así la
diferencia entre escenarios se debe solo al golpe climático y no al azar.
"""

import numpy as np

from app.domain.flujo import caida_por_escenario, ingreso_negocio_esperado
from app.domain.tipos import ContextoDatos, Parametros, Solicitud

SIGMA_MES = 0.20  # variación del ingreso de un mes a otro
SIGMA_ANUAL = 0.10  # año mejor o peor para todo el negocio
DISPERSION_GOLPE = 0.5  # el golpe real va de 50 % a 150 % del esperado


def _lognormal_media_uno(
    rng: np.random.Generator, sigma: float, size: tuple[int, ...]
) -> np.ndarray:
    return rng.lognormal(mean=-(sigma**2) / 2, sigma=sigma, size=size)


def simular_excedente(sol: Solicitud, ctx: ContextoDatos, p: Parametros) -> np.ndarray:
    """Excedente simulado del hogar. Forma (E, N, T), escenarios en orden ESCENARIOS."""
    rng = np.random.default_rng(p.seed)
    ingreso = ingreso_negocio_esperado(sol, ctx)  # (T,)
    caida = caida_por_escenario(sol, ctx)  # (E, T)
    n, t = p.n_trayectorias, sol.plazo_meses

    ruido = _lognormal_media_uno(rng, SIGMA_MES, (1, n, t)) * _lognormal_media_uno(
        rng, SIGMA_ANUAL, (1, n, 1)
    )
    intensidad = rng.uniform(1 - DISPERSION_GOLPE, 1 + DISPERSION_GOLPE, (1, n, 1))
    caida_sim = np.clip(caida[:, None, :] * intensidad, 0.0, 1.0)

    negocio = ingreso[None, None, :] * ruido * (1 - caida_sim)
    return negocio + sol.perfil.otros_ingresos_hogar - sol.perfil.gastos_fijos
