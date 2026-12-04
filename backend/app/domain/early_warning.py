"""Alerta de temporada para orientar el plazo y acompañar al negocio."""

import numpy as np

from app.domain.contract import AlertLevel, DataContext, EarlyWarning, LoanRequest, Parameters
from app.domain.season import months_in_term

MONTH_NAMES = (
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


def risk_in_term(req: LoanRequest, ctx: DataContext) -> np.ndarray:
    """Riesgo climático de la zona para cada mes calendario del plazo."""
    idx, _ = months_in_term(req.start_month, req.term_months)
    return np.asarray(ctx.zone_monthly_risk[req.zone], dtype=float)[idx]


def early_warning(req: LoanRequest, ctx: DataContext, p: Parameters) -> EarlyWarning | None:
    """Recomienda productos y plazos según la temporada, sin decidir la aprobación."""
    risk = risk_in_term(req, ctx)
    mask = risk >= p.zone_alert_threshold
    indices = np.flatnonzero(mask)
    if not indices.size:
        return None
    idx, months = months_in_term(req.start_month, req.term_months)
    peak = float(risk.max())
    level: AlertLevel = "low"
    if peak >= 2 * p.zone_alert_threshold:
        level = "high"
    elif peak >= 1.5 * p.zone_alert_threshold:
        level = "medium"
    first = int(indices[0])
    if first:
        term = first
        unit = "mes" if term == 1 else "meses"
        recommendation = (
            f"Se recomienda capital de trabajo a {term} {unit} para terminar de pagar "
            f"antes de la temporada de lluvias en {MONTH_NAMES[int(idx[first])]}; "
            "un préstamo pequeño durante las lluvias y el crédito normal después."
        )
    else:
        dry = np.flatnonzero(~mask)
        term = int(dry[0]) if dry.size else req.term_months
        recommendation = (
            f"La temporada de lluvias ya empezó: se recomienda un préstamo pequeño por "
            f"{term} {'mes' if term == 1 else 'meses'} y el crédito normal después."
        )
    return EarlyWarning(level, [months[i] for i in indices], term, recommendation)
