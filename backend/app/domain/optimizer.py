"""Cronograma estacional: programa lineal con scipy.optimize.linprog (HiGHS).

Se optimiza en el escenario normal (factores internos). El Niño entra solo en
el plan B (entrevista con el mentor, STACK.md §6.2).

Variables: c_1..c_T (cuotas) y s (holgura mínima). Objetivo: maximizar s.

    VP(c) ≥ VP(fijo)                        la Caja no pierde valor
    c_t ≤ cuantil_ε(excedente_t)            cuota pagable
    c_t ≤ α · E[excedente_t]                cuota ≤ % del excedente
    c_t ≥ min(β · E[excedente_t], fijo)     en meses con ingreso (sin liquidez ociosa)
    c_t ≥ c_min                             hábito de pago
    Σ c ≤ (1 + tope) · Σ fijo               costo acotado
    c_t + s ≤ cuantil_ε(excedente_t)        en meses con ingreso
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from app.domain.contract import Parameters
from app.domain.metrics import discount_factors

# Cuota mínima como fracción de la cuota fija. No está en Parameters todavía:
# hay que acordarlo con Jeffry (contract.py) y con la Caja.
MINIMUM_INSTALLMENT_FRACTION = 0.25
# Si no hay solución, ε se relaja por estos pasos.
EPSILON_STEPS = (0.15, 0.20, 0.30, 0.50)
# Margen por redondear las cuotas a céntimos.
CENT = 0.01


@dataclass(frozen=True)
class ScheduleSolution:
    installments: np.ndarray  # (T,) redondeadas hacia arriba a céntimos
    epsilon_used: float | None  # None si se quitó el límite de cuota pagable
    notices: list[str]


def round_installments(installments: np.ndarray) -> np.ndarray:
    """Hacia arriba a céntimos: el VP para la Caja nunca baja por redondeo."""
    return np.ceil(np.round(installments * 100, 6)) / 100


def minimum_installment(fixed_installment: float) -> float:
    return round(MINIMUM_INSTALLMENT_FRACTION * fixed_installment, 2)


def _solve(
    fixed_installments: np.ndarray,
    annual_rate: float,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
    epsilon: float | None,
    use_beta: bool = True,
) -> np.ndarray | None:
    t = fixed_installments.size
    d = discount_factors(annual_rate, t)
    mean = normal_surplus.mean(axis=0)
    c_min = minimum_installment(float(fixed_installments[0]))

    lb = np.full(t, c_min)
    if use_beta:
        # β nunca obliga a pagar más que la cuota fija: si el excedente es grande
        # frente al préstamo, forzar β · E[excedente] haría prepagar el crédito.
        floor_ = np.minimum(p.capacity_beta * mean, fixed_installments)
        lb[has_income] = np.maximum(lb[has_income], floor_[has_income])

    if epsilon is None:
        ub = np.full(t, np.inf)
        q = mean
    else:
        q = np.quantile(normal_surplus, epsilon, axis=0)
        ub = np.minimum(q, p.surplus_alpha * mean)
    if np.any(ub < lb):
        return None

    # x = [c_1..c_T, s]; minimizar −s
    obj = np.zeros(t + 1)
    obj[-1] = -1.0
    rows = [
        np.append(-d, 0.0),  # −VP(c) ≤ −VP(fijo)
        np.append(np.ones(t), 0.0),  # Σc ≤ tope
    ]
    rhs = [
        -float(d @ fixed_installments),
        (1 + p.total_cost_cap) * float(fixed_installments.sum()) - CENT * t,
    ]
    for i in np.flatnonzero(has_income):
        row = np.zeros(t + 1)
        row[i] = 1.0
        row[-1] = 1.0
        rows.append(row)
        rhs.append(float(q[i]))

    s_bounds = (None, None) if has_income.any() else (0.0, 0.0)
    res = linprog(
        obj,
        A_ub=np.vstack(rows),
        b_ub=np.array(rhs),
        bounds=[
            (float(lo), None if np.isinf(hi) else float(hi)) for lo, hi in zip(lb, ub, strict=True)
        ]
        + [s_bounds],
        method="highs",
    )
    if res.status != 0:
        return None
    return np.asarray(res.x[:t])


def optimize_seasonal(
    fixed_installments: np.ndarray,
    annual_rate: float,
    normal_surplus: np.ndarray,
    has_income: np.ndarray,
    p: Parameters,
) -> ScheduleSolution:
    """Cronograma estacional que el cliente pueda pagar en casi todas las trayectorias.

    normal_surplus: (N, T) simulado en el escenario normal.
    has_income: (T,) bool, meses en que el negocio tiene ingreso.
    Si no hay solución relaja ε; si aun así no hay, quita el límite de cuota
    pagable; como último recurso devuelve el cronograma fijo. Siempre avisa.
    """
    steps: Sequence[float] = [p.late_epsilon] + [e for e in EPSILON_STEPS if e > p.late_epsilon]
    for eps in steps:
        x = _solve(fixed_installments, annual_rate, normal_surplus, has_income, p, eps)
        if x is not None:
            notices = []
            if eps != p.late_epsilon:
                notices.append(
                    f"Se relajó ε de {p.late_epsilon:.2f} a {eps:.2f} "
                    "porque no había cronograma pagable con el valor original."
                )
            return ScheduleSolution(round_installments(x), eps, notices)

    for use_beta in (True, False):
        x = _solve(fixed_installments, annual_rate, normal_surplus, has_income, p, None, use_beta)
        if x is not None:
            notice = (
                "El excedente proyectado no alcanza para una cuota pagable en todos "
                "los meses: el cronograma estacional solo respeta VP, cuota mínima "
                "y costo total. Revisar monto o plazo."
            )
            return ScheduleSolution(round_installments(x), None, [notice])

    return ScheduleSolution(
        fixed_installments.copy(),
        None,
        ["No hay cronograma estacional que cumpla las reglas: se usa el fijo."],
    )
