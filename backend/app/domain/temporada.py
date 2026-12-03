"""Temporada del negocio: meses del plazo y factores mensuales de ingreso.

Convención: la cuota t (t = 1..n) cae en el mes calendario mes_inicio + (t − 1).
"""

from collections.abc import Sequence
from datetime import date

import numpy as np

from app.domain.tipos import PerfilCliente

# Peso que el cliente da a sus meses fuertes y flojos frente a un mes normal.
PESO_MES_FUERTE = 1.3
PESO_MES_FLOJO = 0.7
# Cuántos meses declarados hacen falta para que el cliente pese lo mismo que el giro.
K_CONFIANZA = 4.0


def meses_del_plazo(mes_inicio: date, plazo_meses: int) -> tuple[np.ndarray, list[str]]:
    """Índice de mes calendario (0 = enero) y etiqueta "YYYY-MM" de cada cuota."""
    base = mes_inicio.year * 12 + (mes_inicio.month - 1)
    absolutos = base + np.arange(plazo_meses)
    etiquetas = [f"{a // 12:04d}-{a % 12 + 1:02d}" for a in absolutos.tolist()]
    return absolutos % 12, etiquetas


def _indices(meses: Sequence[int]) -> list[int]:
    fuera = [m for m in meses if not 1 <= m <= 12]
    if fuera:
        raise ValueError(f"Meses fuera de rango (1..12): {fuera}")
    return [m - 1 for m in meses]


def factores_mensuales(perfil: PerfilCliente, estacionalidad_giro: np.ndarray) -> np.ndarray:
    """12 factores de ingreso del negocio; promedio 1 en los meses con ingreso.

    Promedio ponderado entre la temporada del giro y lo que declaró el cliente:
    con pocos meses declarados pesa más el giro; con más, el cliente. Los
    meses_sin_ingreso (ciclo productivo) quedan en cero, y el ingreso típico se
    interpreta como el promedio de los meses en que sí hay ingreso.
    """
    giro = np.asarray(estacionalidad_giro, dtype=float)
    if giro.shape != (12,) or giro.mean() <= 0:
        raise ValueError("La estacionalidad del giro debe tener 12 factores positivos")

    cliente = np.ones(12)
    cliente[_indices(perfil.meses_fuertes)] = PESO_MES_FUERTE
    cliente[_indices(perfil.meses_flojos)] = PESO_MES_FLOJO

    n_declarados = len(set(perfil.meses_fuertes) | set(perfil.meses_flojos))
    w = n_declarados / (n_declarados + K_CONFIANZA)
    f = (1 - w) * giro / giro.mean() + w * cliente / cliente.mean()

    f[_indices(perfil.meses_sin_ingreso)] = 0.0
    con_ingreso = f > 0
    if not con_ingreso.any():
        return f
    return f / f[con_ingreso].mean()
