"""Flujo esperado del hogar en cada escenario climático."""

import numpy as np

from app.domain.temporada import factores_mensuales, meses_del_plazo
from app.domain.tipos import ESCENARIOS, ContextoDatos, Solicitud


def ingreso_negocio_esperado(sol: Solicitud, ctx: ContextoDatos) -> np.ndarray:
    """Ingreso del negocio en el escenario normal, por mes del plazo. Forma (T,)."""
    idx, _ = meses_del_plazo(sol.mes_inicio, sol.plazo_meses)
    f = factores_mensuales(sol.perfil, ctx.estacionalidad[sol.giro])
    return sol.perfil.ingreso_mensual_tipico * f[idx]


def forma_lluvias(zona: str, ctx: ContextoDatos) -> np.ndarray:
    """Riesgo de la zona por mes reescalado a 0..1: dónde cae el golpe en el año."""
    riesgo = np.asarray(ctx.riesgo_zona_mes[zona], dtype=float)
    pico = riesgo.max()
    return riesgo / pico if pico > 0 else np.zeros(12)


def caida_por_escenario(sol: Solicitud, ctx: ContextoDatos) -> np.ndarray:
    """Caída proporcional del ingreso del negocio. Forma (E, T), orden ESCENARIOS.

    golpe[escenario][giro] × exposición de la zona, concentrado en los meses de
    lluvia de la zona.
    """
    idx, _ = meses_del_plazo(sol.mes_inicio, sol.plazo_meses)
    forma = forma_lluvias(sol.zona, ctx)[idx]
    expo = ctx.exposicion_zona[sol.zona]
    golpes = np.array([ctx.golpe[esc][sol.giro] for esc in ESCENARIOS])
    return np.clip(golpes[:, None] * expo * forma[None, :], 0.0, 1.0)


def excedente_esperado(sol: Solicitud, ctx: ContextoDatos) -> np.ndarray:
    """Excedente del hogar = negocio × (1 − caída) + otros ingresos − gastos. (E, T)."""
    ingreso = ingreso_negocio_esperado(sol, ctx)
    caida = caida_por_escenario(sol, ctx)
    p = sol.perfil
    return ingreso[None, :] * (1 - caida) + p.otros_ingresos_hogar - p.gastos_fijos
