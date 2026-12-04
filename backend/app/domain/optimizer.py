"""Cronograma estacional: programa lineal con scipy.optimize.linprog (HiGHS).

Se optimiza en el escenario normal (factores internos). El Niño entra solo en
el plan B (entrevista con el mentor, STACK.md §6.2).

Variables: c_1..c_T (cuotas), s (holgura mínima del mes) y u (holgura mínima de la caja
acumulada). Objetivo: maximizar s + u.

    VP(c) ≥ VP(fijo)                        la Caja no pierde valor
    c_t ≤ cuantil_ε(excedente_t)            cuota pagable
    c_t ≤ α · E[excedente_t]                capacidad: 30–40 % del saldo neto (experto)
    c_t ≥ min(β · E[excedente_t], fijo)     en meses con ingreso (sin liquidez ociosa)
    c_t ≥ c_min                             hábito de pago, salvo en la gracia
    c_t = 0  |  c_t = intereses del mes     gracia total | parcial
    Σ c ≤ (1 + tope) · Σ fijo               costo acotado
    c_t + s ≤ cuantil_ε(excedente_t)        en meses con ingreso
    Σ_{τ≤t} c_τ + u ≤ cuantil_ε(Σ_{τ≤t} excedente_τ)   caja acumulada, todos los meses

La segunda holgura evita cargar la cuota alta en el primer mes fuerte, cuando todavía no
hay nada ahorrado: sin ella, el estacional podía atrasar más que el fijo en los créditos
que superan la capacidad de pago (el optimizador solo miraba cada mes por separado).
Sin límite de cuota pagable (capacity, free), las dos holguras usan la media.

Si no hay solución, se relaja en este orden y siempre se avisa: ε por pasos;
solo la regla de capacidad (α); sin límites de pago (con el monto máximo
recomendable); y como último recurso, el cronograma fijo.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.optimize import linprog

from app.domain.contract import Parameters
from app.domain.grace import GracePlan
from app.domain.metrics import discount_factors, monthly_rate

# Cuota mínima como fracción de la cuota fija. No está en Parameters todavía:
# hay que acordarlo con Jeffry (contract.py) y con la Caja.
MINIMUM_INSTALLMENT_FRACTION = 0.25
# Si no hay solución, ε se relaja por estos pasos.
EPSILON_STEPS = (0.15, 0.20, 0.30, 0.50)
# Margen por redondear las cuotas a céntimos.
CENT = 0.01
# Pasos de la búsqueda binaria del monto máximo (precisión ~ 1e-4 del monto).
MAX_AMOUNT_ITERATIONS = 14

# payable: cuantil ε y α · media; capacity: solo α · media; free: sin tope por mes.
Limits = Literal["payable", "capacity", "free"]


@dataclass(frozen=True)
class ScheduleSolution:
    installments: np.ndarray  # (T,) redondeadas hacia arriba a céntimos
    epsilon_used: float | None  # None si se quitó el límite de cuota pagable
    notices: list[str]


def round_installments(installments: np.ndarray) -> np.ndarray:
    """Hacia arriba a céntimos: el VP para la Caja nunca baja por redondeo."""
    return np.ceil(np.round(installments * 100, 6)) / 100


def minimum_installment(fixed_installment: float) -> float:
    """Cuota mínima fuera del período de gracia."""
    return round(MINIMUM_INSTALLMENT_FRACTION * fixed_installment, 2)


def _interest_only_rows(
    amount: float, annual_rate: float, mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Igualdades c_i = r · saldo_i en los meses de gracia parcial.

    saldo_i = A·(1+r)^i − Σ_{k<i} c_k·(1+r)^(i−1−k), así que
    c_i + r · Σ_{k<i} c_k·(1+r)^(i−1−k) = r · A · (1+r)^i.
    """
    r = monthly_rate(annual_rate)
    t = mask.size
    idx = np.flatnonzero(mask)
    a_eq = np.zeros((idx.size, t + 1))
    b_eq = np.zeros(idx.size)
    for row, i in enumerate(idx):
        a_eq[row, i] = 1.0
        k = np.arange(i)
        a_eq[row, k] = r * (1 + r) ** (i - 1 - k)
        b_eq[row] = r * amount * (1 + r) ** i
    return a_eq, b_eq


def _bounds(
    fixed_installments: np.ndarray,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
    epsilon: float | None,
    limits: Limits,
    use_beta: bool,
    grace: GracePlan | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cota inferior, superior y cuantil de cada mes."""
    t = fixed_installments.size
    mean = normal_surplus.mean(axis=0)
    lb = np.full(t, minimum_installment(float(fixed_installments[0])))
    if use_beta:
        # β nunca obliga a pagar más que la cuota fija: si el excedente es grande
        # frente al préstamo, forzar β · E[excedente] haría prepagar el crédito.
        floor_ = np.minimum(p.capacity_beta * mean, fixed_installments)
        lb[has_income] = np.maximum(lb[has_income], floor_[has_income])

    if limits == "payable" and epsilon is not None:
        q = np.quantile(normal_surplus, epsilon, axis=0)
        ub = np.minimum(q, p.surplus_alpha * mean)
    elif limits == "capacity":
        q = mean
        ub = p.surplus_alpha * mean
    else:
        q = mean
        ub = np.full(t, np.inf)

    if grace is not None:
        lb[grace.mask] = 0.0
        ub[grace.mask] = 0.0 if grace.kind == "full" else np.inf
    return lb, ub, q


def _solve(
    fixed_installments: np.ndarray,
    annual_rate: float,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
    epsilon: float | None,
    limits: Limits = "payable",
    use_beta: bool = True,
    grace: GracePlan | None = None,
) -> np.ndarray | None:
    t = fixed_installments.size
    d = discount_factors(annual_rate, t)
    lb, ub, q = _bounds(
        fixed_installments, normal_surplus, has_income, p, epsilon, limits, use_beta, grace
    )
    if np.any(ub < lb):
        return None

    # x = [c_1..c_T, s, u]: s es la holgura del mes y u la de la caja acumulada.
    # Minimizar −(s + u). Van separadas: si compartieran una sola, cuando el último mes es el
    # único que limita (excedente negativo en todo el plazo) convendría adelantar el pago para
    # bajar los intereses, y saldría una primera cuota enorme.
    n = t + 2
    obj = np.zeros(n)
    obj[t:] = -1.0
    rows = [
        np.append(-d, [0.0, 0.0]),  # −VP(c) ≤ −VP(fijo)
        np.append(np.ones(t), [0.0, 0.0]),  # Σc ≤ tope
    ]
    rhs = [
        -float(d @ fixed_installments),
        (1 + p.total_cost_cap) * float(fixed_installments.sum()) - CENT * t,
    ]
    for i in np.flatnonzero(has_income):
        row = np.zeros(n)
        row[i] = 1.0
        row[t] = 1.0
        rows.append(row)
        rhs.append(float(q[i]))
    # Caja acumulada: lo pagado hasta el mes t no supera lo que entró hasta t. Sin esto, la
    # cuota alta podía caer en el primer mes fuerte, cuando aún no hay nada ahorrado.
    cumulative = np.cumsum(normal_surplus, axis=1)
    if limits == "payable" and epsilon is not None:
        q_cumulative = np.quantile(cumulative, epsilon, axis=0)
    else:
        q_cumulative = cumulative.mean(axis=0)
    if has_income.any():
        for i in range(t):
            row = np.zeros(n)
            row[: i + 1] = 1.0
            row[t + 1] = 1.0
            rows.append(row)
            rhs.append(float(q_cumulative[i]))

    a_eq = b_eq = None
    if grace is not None and grace.kind == "partial":
        amount = float(d @ fixed_installments)
        a_eq, b_eq = _interest_only_rows(amount, annual_rate, grace.mask)
        a_eq = np.hstack([a_eq, np.zeros((a_eq.shape[0], 1))])

    s_bounds = (None, None) if has_income.any() else (0.0, 0.0)
    res = linprog(
        obj,
        A_ub=np.vstack(rows),
        b_ub=np.array(rhs),
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=[
            (float(lo), None if np.isinf(hi) else float(hi)) for lo, hi in zip(lb, ub, strict=True)
        ]
        + [s_bounds, s_bounds],
        method="highs",
    )
    if res.status != 0:
        return None
    return np.asarray(res.x[:t])


def max_affordable_amount(
    fixed_installments: np.ndarray,
    annual_rate: float,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
    grace: GracePlan | None = None,
) -> float:
    """Monto máximo con el que se cumple la regla de capacidad (cuota ≤ α del excedente).

    Búsqueda binaria sobre la escala del crédito con el mismo programa lineal.
    """
    amount = float(discount_factors(annual_rate, fixed_installments.size) @ fixed_installments)
    lo, hi = 0.0, 1.0
    for _ in range(MAX_AMOUNT_ITERATIONS):
        mid = (lo + hi) / 2
        x = _solve(
            fixed_installments * mid,
            annual_rate,
            normal_surplus,
            has_income,
            p,
            None,
            "capacity",
            grace=grace,
        )
        lo, hi = (mid, hi) if x is not None else (lo, mid)
    return lo * amount


def _over_capacity_notice(max_amount: float, p: Parameters) -> str:
    if max_amount < 1:
        return (
            "El excedente del hogar no alcanza para pagar en algunos meses, ni con la "
            "cuota mínima. Revisar gastos, otros créditos o el período de gracia. "
            "El cronograma estacional mostrado solo respeta VP, cuota mínima y costo total."
        )
    return (
        f"El crédito supera la capacidad de pago (cuota de hasta {p.surplus_alpha:.0%} "
        f"del excedente promedio). Con este plazo, el monto máximo recomendable es "
        f"S/ {max_amount:,.0f}. El cronograma estacional mostrado solo respeta VP, "
        "cuota mínima y costo total."
    )


def optimize_seasonal(
    fixed_installments: np.ndarray,
    annual_rate: float,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
    grace: GracePlan | None = None,
) -> ScheduleSolution:
    """Cronograma estacional que el cliente pueda pagar en casi todas las trayectorias.

    normal_surplus: (N, T) simulado en el escenario normal.
    has_income: (T,) bool, meses en que el negocio tiene ingreso.
    grace: meses con gracia total o parcial (ver grace.py), o None.
    """
    args = (fixed_installments, annual_rate, normal_surplus, has_income, p)
    steps = [p.late_epsilon] + [e for e in EPSILON_STEPS if e > p.late_epsilon]
    for eps in steps:
        x = _solve(*args, eps, "payable", grace=grace)
        if x is not None:
            notices = []
            if eps != p.late_epsilon:
                notices.append(
                    f"Se relajó ε de {p.late_epsilon:.2f} a {eps:.2f} "
                    "porque no había cronograma pagable con el valor original."
                )
            return ScheduleSolution(round_installments(x), eps, notices)

    x = _solve(*args, None, "capacity", grace=grace)
    if x is not None:
        notice = (
            f"Ningún cronograma es pagable en el {1 - EPSILON_STEPS[-1]:.0%} de los casos "
            f"simulados; se respeta la regla de capacidad (cuota de hasta "
            f"{p.surplus_alpha:.0%} del excedente promedio)."
        )
        return ScheduleSolution(round_installments(x), None, [notice])

    for use_beta in (True, False):
        x = _solve(*args, None, "free", use_beta, grace)
        if x is not None:
            max_amount = max_affordable_amount(*args, grace)
            return ScheduleSolution(
                round_installments(x), None, [_over_capacity_notice(max_amount, p)]
            )

    return ScheduleSolution(
        fixed_installments.copy(),
        None,
        ["No hay cronograma estacional que cumpla las reglas: se usa el fijo."],
    )
