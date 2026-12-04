"""Cobranza prioritaria: qué créditos de una zona atender primero en un mes.

Para cada crédito vigente en el mes se compara la cuota fija (método francés) con el
excedente esperado del hogar en ese mes en cada escenario climático, ponderado por el estado
ENFEN. Solo usa el giro, la zona y los montos: nunca nombres, DNI ni RUC. Los cortes de las
acciones son supuestos a calibrar con la Caja.

Cada crédito sale con su id (el uuid de `portfolio_loans` o de la copia local; si la cartera
no trae ids, uno estable derivado de sus datos) y una referencia corta legible sacada del id.
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np

from app.domain.cash_flow import expected_surplus
from app.domain.contract import SCENARIOS, DataContext, EnfenStatus, LoanRequest, Parameters
from app.domain.metrics import balances, fixed_installment
from app.domain.planning import enfen_risk_factor
from app.domain.scenarios import scenario_probabilities
from app.domain.season import months_in_term

CollectionAction = Literal["offer_plan_b", "visit", "call_before_due"]

# Supuestos a calibrar con la Caja: desde aquí conviene visitar al cliente.
VISIT_PRESSURE = 0.8  # la cuota se come el 80 % del excedente esperado del mes
VISIT_SHORTFALL = 0.2  # o hay 20 % de probabilidad de que la cuota no quepa en el mes
MAX_PRESSURE = 10.0  # tope de la presión para responder (excedente casi nulo o negativo)

ACTION_RANK: dict[CollectionAction, int] = {"offer_plan_b": 0, "visit": 1, "call_before_due": 2}


@dataclass(frozen=True)
class CollectionItem:
    """Un crédito de la cobranza prioritaria, sin datos personales."""

    loan_id: str  # id del crédito en la cartera (uuid)
    loan_ref: str  # referencia corta y legible, sacada del id
    business_type: str
    balance: float  # saldo de capital al inicio del mes
    installment: float  # cuota fija del mes
    expected_surplus: float  # excedente esperado del hogar en el mes (puede ser negativo)
    p_shortfall: float  # probabilidad de que la cuota supere el excedente del mes
    payment_pressure: float  # cuota / excedente esperado (1 = se come todo el excedente)
    action: CollectionAction
    reason: str


# Para los ids derivados: los mismos datos del crédito dan siempre el mismo uuid.
_DERIVED_ID_NAMESPACE = uuid.UUID("3b7d0c2e-8f4a-5e61-b9d2-c0ffee202612")


def _loan_key(req: LoanRequest) -> str:
    return repr(
        (
            req.business_type,
            req.zone,
            req.amount,
            req.term_months,
            req.annual_rate,
            req.start_month.isoformat(),
            repr(req.profile),
        )
    )


def stable_loan_ids(portfolio: Sequence[LoanRequest]) -> list[str]:
    """Ids estables para una cartera sin ids (demostración o archivo sin columna `id`).

    Cada id es un uuid5 de los datos del crédito; si dos créditos son idénticos, el segundo
    suma su número de aparición, así que los ids no se repiten y no cambian
    entre arranques mientras la cartera sea la misma.
    """
    seen: Counter[str] = Counter()
    ids: list[str] = []
    for req in portfolio:
        key = _loan_key(req)
        seen[key] += 1
        name = key if seen[key] == 1 else f"{key}#{seen[key]}"
        ids.append(str(uuid.uuid5(_DERIVED_ID_NAMESPACE, name)))
    return ids


def loan_ref(loan_id: str) -> str:
    """Referencia corta y legible de un crédito: los 8 primeros caracteres de su id."""
    compact = "".join(c for c in loan_id if c.isalnum()).upper()
    return f"CR-{compact[:8]}"


def zone_month_risk(zone: str, month: date, status: EnfenStatus, ctx: DataContext) -> float:
    """Riesgo de impacto de la zona en el mes, igual que en `plan_zones`."""
    if zone not in ctx.zone_exposure:
        raise ValueError(f"Zona sin datos en el contexto: {zone!r}")
    base = float(ctx.zone_monthly_risk[zone][month.month - 1])
    return min(1.0, base * enfen_risk_factor(status, ctx))


def _action(
    zone_risk: float,
    threshold: float,
    shortfall_if_hit: bool,
    p_shortfall: float,
    pressure: float,
    visit_pressure: float = VISIT_PRESSURE,
    visit_shortfall: float = VISIT_SHORTFALL,
) -> tuple[CollectionAction, str]:
    """Acción sugerida y su porqué. El plan B solo en meses de riesgo de la zona."""
    if zone_risk >= threshold and shortfall_if_hit:
        return (
            "offer_plan_b",
            "Mes de riesgo en la zona y la cuota no cabe si llegan las lluvias: ofrecer el "
            "plan B (se activa con el aviso del ENFEN y solo si el cliente acepta)",
        )
    if p_shortfall >= visit_shortfall or pressure >= visit_pressure:
        return (
            "visit",
            f"La cuota se lleva el {min(pressure, 9.99):.0%} del excedente esperado del mes: "
            "visitar para revisar el flujo del negocio",
        )
    return "call_before_due", "Cuota holgada: llamar antes del vencimiento para recordarla"


def prioritize_collection(
    portfolio: Sequence[LoanRequest],
    zone: str,
    month: date,
    status: EnfenStatus,
    ctx: DataContext,
    p: Parameters,
    visit_pressure: float = VISIT_PRESSURE,
    visit_shortfall: float = VISIT_SHORTFALL,
    loan_ids: Sequence[str] | None = None,
) -> list[CollectionItem]:
    """Créditos de la zona con cuota en el mes, del más urgente al menos urgente.

    Orden: acción (plan B, visita, llamada), luego probabilidad de que la cuota no quepa,
    luego presión de pago y luego saldo. Se ignora el día de `month`. Los cortes de la visita
    son los supuestos de arriba; la API los toma de la configuración. `loan_ids` va en el
    mismo orden que `portfolio`; sin él se usan los ids estables de `stable_loan_ids`.
    """
    if loan_ids is None:
        loan_ids = stable_loan_ids(portfolio)
    elif len(loan_ids) != len(portfolio):
        raise ValueError("loan_ids debe tener un id por crédito de la cartera")
    zone_risk = zone_month_risk(zone, month, status, ctx)
    label = f"{month.year:04d}-{month.month:02d}"
    probs = scenario_probabilities(status, ctx)
    weights = np.array([probs[s] for s in SCENARIOS])
    hit = SCENARIOS.index("strong_nino")
    seen: Counter[str] = Counter()
    items: list[CollectionItem] = []
    for loan_id, req in zip(loan_ids, portfolio, strict=True):
        if req.zone != zone:
            continue
        _, labels = months_in_term(req.start_month, req.term_months)
        if label not in labels:
            continue
        t = labels.index(label)
        installment = fixed_installment(req.amount, req.annual_rate, req.term_months)
        balance = float(balances(req.amount, req.annual_rate, [installment] * req.term_months)[t])
        surplus = expected_surplus(req, ctx)[:, t]
        expected = float(weights @ surplus)
        p_shortfall = float(weights @ (installment > surplus))
        pressure = MAX_PRESSURE if expected <= 0 else min(MAX_PRESSURE, installment / expected)
        action, reason = _action(
            zone_risk,
            p.zone_alert_threshold,
            installment > surplus[hit],
            p_shortfall,
            pressure,
            visit_pressure,
            visit_shortfall,
        )
        ref = loan_ref(loan_id)
        seen[ref] += 1
        if seen[ref] > 1:
            ref = f"{ref}-{seen[ref]}"
        items.append(
            CollectionItem(
                loan_id=loan_id,
                loan_ref=ref,
                business_type=req.business_type,
                balance=balance,
                installment=installment,
                expected_surplus=expected,
                p_shortfall=min(1.0, max(0.0, p_shortfall)),
                payment_pressure=pressure,
                action=action,
                reason=reason,
            )
        )
    items.sort(
        key=lambda i: (ACTION_RANK[i.action], -i.p_shortfall, -i.payment_pressure, -i.balance)
    )
    return items
