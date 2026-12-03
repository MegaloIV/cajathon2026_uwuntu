"""Métricas financieras básicas: cuota fija, valor presente y costo total.

Convención: la cuota t (t = 1..n) se paga al final del mes t desde el desembolso.
"""

from collections.abc import Sequence

import numpy as np


def tasa_mensual(tea: float) -> float:
    """Tasa efectiva mensual equivalente a una TEA."""
    if tea <= -1:
        raise ValueError("La TEA debe ser mayor que -100 %")
    return (1.0 + tea) ** (1.0 / 12.0) - 1.0


def cuota_fija(monto: float, tea: float, plazo_meses: int) -> float:
    """Cuota constante por el método francés."""
    if monto <= 0:
        raise ValueError("El monto debe ser positivo")
    if plazo_meses <= 0:
        raise ValueError("El plazo debe ser de al menos un mes")
    r = tasa_mensual(tea)
    if r == 0:
        return monto / plazo_meses
    return monto * r / (1.0 - (1.0 + r) ** -plazo_meses)


def factores_descuento(tasa_descuento_anual: float, plazo_meses: int) -> np.ndarray:
    """Factor 1 / (1 + r)^t para t = 1..n."""
    r = tasa_mensual(tasa_descuento_anual)
    t = np.arange(1, plazo_meses + 1)
    return (1.0 + r) ** -t


def vp_caja(cuotas: Sequence[float] | np.ndarray, tasa_descuento_anual: float) -> float:
    """Valor presente de un cronograma para la Caja.

    Si se descuenta a la misma TEA del crédito, el VP del cronograma fijo es
    igual al monto prestado. La tasa de descuento queda como parámetro porque
    la Caja todavía no ha dicho con cuál compara cronogramas.
    """
    c = np.asarray(cuotas, dtype=float)
    return float(c @ factores_descuento(tasa_descuento_anual, c.size))


def costo_total_cliente(cuotas: Sequence[float] | np.ndarray) -> float:
    """Suma de lo que paga el cliente en todo el crédito."""
    return float(np.sum(np.asarray(cuotas, dtype=float)))


def saldos(monto: float, tea: float, cuotas: Sequence[float] | np.ndarray) -> np.ndarray:
    """Saldo de capital al inicio de cada mes (antes de pagar la cuota de ese mes)."""
    r = tasa_mensual(tea)
    c = np.asarray(cuotas, dtype=float)
    out = np.empty(c.size)
    saldo = monto
    for t, cuota in enumerate(c):
        out[t] = saldo
        saldo = saldo * (1.0 + r) - cuota
    return out


def intereses_mes(saldo: float, tea: float) -> float:
    """Intereses que genera un saldo en un mes (para la gracia parcial)."""
    return saldo * tasa_mensual(tea)


def p_atraso(cuotas: Sequence[float] | np.ndarray, excedente: np.ndarray) -> np.ndarray:
    """Probabilidad de que alguna cuota supere el excedente del mes.

    excedente tiene forma (..., N, T); devuelve una probabilidad por cada
    índice anterior (por ejemplo, una por escenario si es (E, N, T)).
    """
    c = np.asarray(cuotas, dtype=float)
    return np.mean(np.any(c > excedente, axis=-1), axis=-1)
