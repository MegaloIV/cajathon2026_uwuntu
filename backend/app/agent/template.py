"""Explicación de un cronograma por plantilla, sin LLM.

Es el respaldo de `explanation.py`: se usa cuando el LLM falla o no hay internet, y
mientras el agente no esté conectado.
"""

import math
import re
from collections.abc import Sequence

from app.domain.contract import ScheduleType

_KIND_NAME: dict[ScheduleType, str] = {
    "fixed": "de cuota fija",
    "seasonal": "estacional",
    "seasonal_plan_b": "estacional con plan B",
}

_MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

MONTH_NAMES = _MONTH_NAMES  # nombres de los meses, enero primero


_MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")


def month_name(month: str) -> str:
    """'2027-03' → 'marzo de 2027'; `ValueError` si no es un mes "YYYY-MM" válido."""
    match = _MONTH.fullmatch(month)
    if match is None:
        raise ValueError(f"Mes inválido (se espera YYYY-MM con mes de 01 a 12): {month!r}")
    return f"{_MONTH_NAMES[int(match[2]) - 1]} de {match[1]}"


def soles(amount: float) -> str:
    """1480.2 → 'S/ 1,480.20'; `ValueError` si el monto no es finito."""
    if isinstance(amount, bool) or not math.isfinite(amount):
        raise ValueError(f"Monto inválido: {amount!r}")
    # + 0.0 convierte -0.0 en 0.0: un redondeo a cero nunca sale como "S/ -0.00".
    return f"S/ {round(amount, 2) + 0.0:,.2f}"


def explain(
    kind: ScheduleType,
    installments: Sequence[tuple[str, float]],
    grace_months: Sequence[str],
    partial_grace: bool,
    plan_b_months: Sequence[str],
) -> str:
    """Explicación en lenguaje simple de un cronograma."""
    if not installments:
        raise ValueError("El cronograma no tiene cuotas")
    highest = max(installments, key=lambda c: c[1])
    lowest = min(installments, key=lambda c: c[1])
    parts = [
        f"Con el cronograma {_KIND_NAME[kind]} pagarás {len(installments)} cuotas, "
        f"de {month_name(installments[0][0])} a {month_name(installments[-1][0])}."
    ]
    if kind == "fixed":
        parts.append(f"Todas las cuotas son de {soles(highest[1])}.")
    else:
        parts.append(
            f"Pagas más cuando tu negocio vende más: la cuota más alta es de {soles(highest[1])} "
            f"en {month_name(highest[0])} y la más baja de {soles(lowest[1])} "
            f"en {month_name(lowest[0])}."
        )
    if grace_months:
        what_you_pay = "solo los intereses" if partial_grace else "nada"
        parts.append(
            f"Mientras tu negocio no tiene ingresos ({len(grace_months)} meses desde "
            f"{month_name(grace_months[0])}) pagas {what_you_pay}."
        )
    if plan_b_months:
        parts.append(
            "Si el ENFEN declara alerta o tu zona entra en emergencia, la Caja te ofrecerá "
            "el plan B: en los meses de lluvia pagarías una cuota mínima y la diferencia se "
            "recuperaría en tus meses fuertes. Tú decides si lo aceptas. Si no pasa nada, "
            "tu cronograma no cambia."
        )
    return " ".join(parts)
