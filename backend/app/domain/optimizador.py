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

from app.domain.metricas import factores_descuento
from app.domain.tipos import Parametros

# Cuota mínima como fracción de la cuota fija. No está en Parametros todavía:
# hay que acordarlo con Jeffry (tipos.py) y con la Caja.
FRACCION_CUOTA_MINIMA = 0.25
# Si no hay solución, ε se relaja por estos pasos.
PASOS_EPSILON = (0.15, 0.20, 0.30, 0.50)
# Margen por redondear las cuotas a céntimos.
CENTIMO = 0.01


@dataclass(frozen=True)
class SolucionCronograma:
    cuotas: np.ndarray  # (T,) redondeadas hacia arriba a céntimos
    epsilon_usado: float | None  # None si se quitó el límite de cuota pagable
    avisos: list[str]


def redondear_cuotas(cuotas: np.ndarray) -> np.ndarray:
    """Hacia arriba a céntimos: el VP para la Caja nunca baja por redondeo."""
    return np.ceil(np.round(cuotas * 100, 6)) / 100


def cuota_minima(cuota_fija: float) -> float:
    return round(FRACCION_CUOTA_MINIMA * cuota_fija, 2)


def _resolver(
    cuotas_fijas: np.ndarray,
    tea: float,
    excedente_normal: np.ndarray,
    con_ingreso: np.ndarray,
    p: Parametros,
    epsilon: float | None,
    usar_beta: bool = True,
) -> np.ndarray | None:
    t = cuotas_fijas.size
    d = factores_descuento(tea, t)
    media = excedente_normal.mean(axis=0)
    c_min = cuota_minima(float(cuotas_fijas[0]))

    lb = np.full(t, c_min)
    if usar_beta:
        # β nunca obliga a pagar más que la cuota fija: si el excedente es grande
        # frente al préstamo, forzar β · E[excedente] haría prepagar el crédito.
        piso = np.minimum(p.beta_capacidad * media, cuotas_fijas)
        lb[con_ingreso] = np.maximum(lb[con_ingreso], piso[con_ingreso])

    if epsilon is None:
        ub = np.full(t, np.inf)
        q = media
    else:
        q = np.quantile(excedente_normal, epsilon, axis=0)
        ub = np.minimum(q, p.alfa_excedente * media)
    if np.any(ub < lb):
        return None

    # x = [c_1..c_T, s]; minimizar −s
    obj = np.zeros(t + 1)
    obj[-1] = -1.0
    filas = [
        np.append(-d, 0.0),  # −VP(c) ≤ −VP(fijo)
        np.append(np.ones(t), 0.0),  # Σc ≤ tope
    ]
    lados = [
        -float(d @ cuotas_fijas),
        (1 + p.tope_costo_total) * float(cuotas_fijas.sum()) - CENTIMO * t,
    ]
    for i in np.flatnonzero(con_ingreso):
        fila = np.zeros(t + 1)
        fila[i] = 1.0
        fila[-1] = 1.0
        filas.append(fila)
        lados.append(float(q[i]))

    cotas_s = (None, None) if con_ingreso.any() else (0.0, 0.0)
    res = linprog(
        obj,
        A_ub=np.vstack(filas),
        b_ub=np.array(lados),
        bounds=[
            (float(lo), None if np.isinf(hi) else float(hi)) for lo, hi in zip(lb, ub, strict=True)
        ]
        + [cotas_s],
        method="highs",
    )
    if res.status != 0:
        return None
    return np.asarray(res.x[:t])


def optimizar_estacional(
    cuotas_fijas: np.ndarray,
    tea: float,
    excedente_normal: np.ndarray,
    con_ingreso: np.ndarray,
    p: Parametros,
) -> SolucionCronograma:
    """Cronograma estacional que el cliente pueda pagar en casi todas las trayectorias.

    excedente_normal: (N, T) simulado en el escenario normal.
    con_ingreso: (T,) bool, meses en que el negocio tiene ingreso.
    Si no hay solución relaja ε; si aun así no hay, quita el límite de cuota
    pagable; como último recurso devuelve el cronograma fijo. Siempre avisa.
    """
    pasos: Sequence[float] = [p.epsilon_atraso] + [e for e in PASOS_EPSILON if e > p.epsilon_atraso]
    for eps in pasos:
        x = _resolver(cuotas_fijas, tea, excedente_normal, con_ingreso, p, eps)
        if x is not None:
            avisos = []
            if eps != p.epsilon_atraso:
                avisos.append(
                    f"Se relajó ε de {p.epsilon_atraso:.2f} a {eps:.2f} "
                    "porque no había cronograma pagable con el valor original."
                )
            return SolucionCronograma(redondear_cuotas(x), eps, avisos)

    for usar_beta in (True, False):
        x = _resolver(cuotas_fijas, tea, excedente_normal, con_ingreso, p, None, usar_beta)
        if x is not None:
            aviso = (
                "El excedente proyectado no alcanza para una cuota pagable en todos "
                "los meses: el cronograma estacional solo respeta VP, cuota mínima "
                "y costo total. Revisar monto o plazo."
            )
            return SolucionCronograma(redondear_cuotas(x), None, [aviso])

    return SolucionCronograma(
        cuotas_fijas.copy(),
        None,
        ["No hay cronograma estacional que cumpla las reglas: se usa el fijo."],
    )
