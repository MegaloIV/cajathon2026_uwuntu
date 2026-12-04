"""Métricas financieras básicas: cuota fija, valor presente y costo total.

Convención: la cuota t (t = 1..n) se paga al final del mes t desde el desembolso.
"""

from collections.abc import Sequence

import numpy as np


def monthly_rate(annual_rate: float) -> float:
    """Tasa efectiva mensual equivalente a una TEA."""
    if annual_rate <= -1:
        raise ValueError("La TEA debe ser mayor que -100 %")
    return (1.0 + annual_rate) ** (1.0 / 12.0) - 1.0


def fixed_installment(amount: float, annual_rate: float, term_months: int) -> float:
    """Cuota constante por el método francés."""
    if amount <= 0:
        raise ValueError("El monto debe ser positivo")
    if term_months <= 0:
        raise ValueError("El plazo debe ser de al menos un mes")
    r = monthly_rate(annual_rate)
    if r == 0:
        return amount / term_months
    return amount * r / (1.0 - (1.0 + r) ** -term_months)


def discount_factors(annual_discount_rate: float, term_months: int) -> np.ndarray:
    """Factor 1 / (1 + r)^t para t = 1..n."""
    r = monthly_rate(annual_discount_rate)
    t = np.arange(1, term_months + 1)
    return (1.0 + r) ** -t


def lender_pv(installments: Sequence[float] | np.ndarray, annual_discount_rate: float) -> float:
    """Valor presente de un cronograma para la Caja.

    Si se descuenta a la misma TEA del crédito, el VP del cronograma fijo es
    igual al monto prestado. La tasa de descuento queda como parámetro porque
    la Caja todavía no ha dicho con cuál compara cronogramas.
    """
    c = np.asarray(installments, dtype=float)
    return float(c @ discount_factors(annual_discount_rate, c.size))


def client_total_cost(installments: Sequence[float] | np.ndarray) -> float:
    """Suma de lo que paga el cliente en todo el crédito."""
    return float(np.sum(np.asarray(installments, dtype=float)))


def balances(
    amount: float, annual_rate: float, installments: Sequence[float] | np.ndarray
) -> np.ndarray:
    """Saldo de capital al inicio de cada mes (antes de pagar la cuota de ese mes)."""
    r = monthly_rate(annual_rate)
    c = np.asarray(installments, dtype=float)
    out = np.empty(c.size)
    balance = amount
    for t, installment in enumerate(c):
        out[t] = balance
        balance = balance * (1.0 + r) - installment
    return out


def monthly_interest(balance: float, annual_rate: float) -> float:
    """Intereses que genera un saldo en un mes (para la gracia parcial)."""
    return balance * monthly_rate(annual_rate)


def p_late(installments: Sequence[float] | np.ndarray, surplus: np.ndarray) -> np.ndarray:
    """Proporción de trayectorias con caja acumulada negativa al pagar alguna cuota.

    La caja empieza en cero y acumula excedente menos cuota: el ahorro de los
    meses buenos paga los meses flojos. Hay atraso si la caja es menor que
    -1e-9 y la cuota es positiva, para no contar errores de redondeo. Un mes
    con cuota cero (gracia total) no cuenta, pero su déficit se arrastra.
    surplus tiene forma (..., N, T); devuelve una probabilidad por cada
    índice anterior (por ejemplo, una por escenario si es (E, N, T)).
    """
    c = np.asarray(installments, dtype=float)
    cash = np.cumsum(surplus - c, axis=-1)
    late = (cash < -1e-9) & (c > 0)
    return np.mean(np.any(late, axis=-1), axis=-1)


def payment_pressure(installments: Sequence[float] | np.ndarray, surplus: np.ndarray) -> np.ndarray:
    """Proporción de trayectorias en que alguna cuota supera el excedente de ese mes.

    A diferencia de `p_late`, no supone que el hogar ahorre: compara cada cuota
    con el excedente del mismo mes, sin caja acumulada. Mide el riesgo de tener
    que "ruletear" (pedir prestado en otra entidad para pagar la cuota de un
    mes flojo), algo que `p_late` no ve si el hogar se gastó la liquidez de los
    meses buenos. Un mes con cuota cero (gracia total) no cuenta; la tolerancia
    de 1e-9 evita contar errores de redondeo. surplus tiene forma (..., N, T) y
    devuelve una probabilidad por cada índice anterior, igual que `p_late`.
    """
    c = np.asarray(installments, dtype=float)
    pressed = (c > surplus + 1e-9) & (c > 0)
    return np.mean(np.any(pressed, axis=-1), axis=-1)


def recovery_month(
    installments: Sequence[float] | np.ndarray,
    annual_rate: float,
    amount: float,
    share: float = 0.5,
) -> int | None:
    """Primer mes en que el VP acumulado recupera la fracción indicada del préstamo."""
    c = np.asarray(installments, dtype=float)
    cumulative = np.cumsum(c * discount_factors(annual_rate, c.size))
    reached = np.flatnonzero(cumulative >= share * amount)
    return int(reached[0]) + 1 if reached.size else None
