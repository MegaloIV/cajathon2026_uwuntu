"""Punto de entrada del motor: lo que llama la API."""

import numpy as np

from app.domain.escenarios import probabilidades_escenarios
from app.domain.flujo import ingreso_negocio_esperado
from app.domain.metricas import costo_total_cliente, cuota_fija, p_atraso, vp_caja
from app.domain.optimizador import optimizar_estacional, redondear_cuotas
from app.domain.simulacion import simular_excedente
from app.domain.temporada import meses_del_plazo
from app.domain.tipos import (
    ESCENARIOS,
    ContextoDatos,
    Cronograma,
    EstadoEnfen,
    Parametros,
    Resultado,
    Solicitud,
    TipoCronograma,
)


def _validar(sol: Solicitud, ctx: ContextoDatos) -> None:
    if sol.giro not in ctx.estacionalidad:
        raise ValueError(f"Giro sin datos en el contexto: {sol.giro!r}")
    if sol.zona not in ctx.exposicion_zona:
        raise ValueError(f"Zona sin datos en el contexto: {sol.zona!r}")
    if sol.monto <= 0 or sol.plazo_meses <= 0:
        raise ValueError("Monto y plazo deben ser positivos")


def _armar(
    tipo: TipoCronograma,
    cuotas: np.ndarray,
    meses: list[str],
    sol: Solicitud,
    excedente: np.ndarray,
    probs: dict[str, float],
) -> Cronograma:
    p_esc = p_atraso(cuotas, excedente)
    p_atraso_esc = {esc: float(p_esc[i]) for i, esc in enumerate(ESCENARIOS)}
    return Cronograma(
        tipo=tipo,
        cuotas=[(m, float(c), False) for m, c in zip(meses, cuotas, strict=True)],
        periodo_gracia=None,
        vp_caja=vp_caja(cuotas, sol.tea),
        costo_total_cliente=costo_total_cliente(cuotas),
        p_atraso=p_atraso_esc,
        p_atraso_ponderada=min(1.0, sum(probs[esc] * p_atraso_esc[esc] for esc in ESCENARIOS)),
        plan_b=None,
    )


def generar_cronogramas(
    sol: Solicitud, estado: EstadoEnfen, ctx: ContextoDatos, p: Parametros
) -> Resultado:
    """Los 3 cronogramas (fijo, estacional, estacional + plan B) con su riesgo.

    Bloque 1: el de plan B es igual al estacional y no hay alerta temprana.
    """
    _validar(sol, ctx)
    probs = probabilidades_escenarios(estado, ctx)
    _, meses = meses_del_plazo(sol.mes_inicio, sol.plazo_meses)
    excedente = simular_excedente(sol, ctx, p)  # (E, N, T)

    fijas = redondear_cuotas(
        np.full(sol.plazo_meses, cuota_fija(sol.monto, sol.tea, sol.plazo_meses))
    )
    con_ingreso = ingreso_negocio_esperado(sol, ctx) > 0
    estacional = optimizar_estacional(
        fijas, sol.tea, excedente[ESCENARIOS.index("normal")], con_ingreso, p
    )

    return Resultado(
        escenarios=probs,
        estado_enfen=estado,
        alerta_temprana=None,
        cronogramas=[
            _armar("fijo", fijas, meses, sol, excedente, probs),
            _armar("estacional", estacional.cuotas, meses, sol, excedente, probs),
            _armar("estacional_plan_b", estacional.cuotas, meses, sol, excedente, probs),
        ],
        avisos=estacional.avisos,
    )
