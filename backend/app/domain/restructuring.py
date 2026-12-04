"""Simulaciones voluntarias de reprogramación y refinanciamiento, sin efectos externos."""

from dataclasses import dataclass, replace
from datetime import date
from math import ceil, isfinite, log1p

import numpy as np

from app.domain.cash_flow import household_balance
from app.domain.contract import (
    ClientProfile,
    GracePeriod,
    GraceType,
    RestructuringKind,
    RestructuringOption,
)
from app.domain.metrics import (
    client_total_cost,
    fixed_installment,
    lender_pv,
    monthly_rate,
    recovery_month,
)
from app.domain.season import income_scale, monthly_factors, months_in_term

NOTICES = (
    "Antes de confirmar, revisar en la central de riesgos si tomó créditos en otras entidades "
    "desde el desembolso (sobreendeudamiento).",
    "Se aplica solo si el cliente lo solicita y acepta.",
)


@dataclass(frozen=True)
class RepaymentCapacity:
    """Cuota que el cliente puede pagar según la nueva evaluación (flujo de caja completo)."""

    business_income: float  # ingreso promedio del negocio en el año, con meses sin ingreso
    household_balance: float  # otros ingresos − gastos fijos − cuotas de otros créditos
    net_surplus: float  # saldo neto mensual: negocio + balance del hogar
    surplus_alpha: float  # parte del saldo neto que puede ir a la cuota
    affordable_installment: float  # surplus_alpha × saldo neto (0 si el saldo es negativo)


def repayment_capacity(profile: ClientProfile, surplus_alpha: float) -> RepaymentCapacity:
    """Cuota pagable desde el flujo de caja de la nueva evaluación.

    La cuota reprogramada es la misma todos los meses: sale del saldo neto promedio del
    año (los meses fuertes, flojos y sin ingreso declarados), no del mes típico. Usa la
    temporada declarada por el cliente, sin la del giro: la reprogramación no depende del
    catálogo.
    """
    if not isfinite(surplus_alpha) or not 0 < surplus_alpha <= 1:
        raise ValueError("SURPLUS_ALPHA debe estar entre 0 y 1")
    factors = monthly_factors(profile, np.ones(12))
    business = income_scale(profile, factors) * float(factors.mean())
    balance = household_balance(profile)
    net = business + balance
    return RepaymentCapacity(
        business_income=business,
        household_balance=balance,
        net_surplus=net,
        surplus_alpha=surplus_alpha,
        affordable_installment=max(0.0, surplus_alpha * net),
    )


def _validate(amount: float, annual_rate: float, term_months: int) -> None:
    if not isfinite(amount) or amount <= 0:
        raise ValueError("El saldo o deuda debe ser positivo y finito")
    if not isfinite(annual_rate) or annual_rate < 0:
        raise ValueError("La TEA debe ser finita y no negativa")
    if type(term_months) is not int or term_months <= 0:
        raise ValueError("El plazo debe ser un número entero positivo de meses")


def _build(
    kind: RestructuringKind,
    amount: float,
    annual_rate: float,
    regular_installment: float,
    term_months: int,
    start_month: date,
    grace_months: int = 0,
    grace_kind: GraceType = "full",
) -> RestructuringOption:
    _, months = months_in_term(start_month, term_months)
    balance = amount
    rate = monthly_rate(annual_rate)
    installments: list[tuple[str, float, bool]] = []
    for index, month in enumerate(months):
        interest_only = index < grace_months and grace_kind == "partial"
        if index < grace_months:
            payment = balance * rate if interest_only else 0.0
        elif index == term_months - 1:
            payment = balance * (1 + rate)
        else:
            payment = regular_installment
        installments.append((month, payment, interest_only))
        balance = balance * (1 + rate) - payment
    amounts = [payment for _, payment, _ in installments]
    # La cuota que se informa tiene que ser una que el cliente realmente paga: con
    # plazo de un mes, o si la gracia cubre todo menos la última, no hay cuota regular
    # y se informa la que cierra el crédito.
    regular = [
        payment for index, payment in enumerate(amounts) if grace_months <= index < term_months - 1
    ]
    return RestructuringOption(
        kind=kind,
        installments=installments,
        term_months=term_months,
        regular_installment=regular[0] if regular else amounts[-1],
        grace_period=GracePeriod(grace_kind, months[:grace_months]) if grace_months else None,
        client_total_cost=client_total_cost(amounts),
        lender_pv=lender_pv(amounts, annual_rate),
        recovery_time_months=recovery_month(amounts, annual_rate, amount),
        notices=list(NOTICES),
    )


def reschedule(
    outstanding_principal: float,
    annual_rate: float,
    affordable_installment: float,
    start_month: date,
    max_term_months: int = 60,
) -> RestructuringOption:
    """Extiende el plazo a la misma TEA y ajusta la última cuota para cancelar el saldo."""
    _validate(outstanding_principal, annual_rate, max_term_months)
    if not isfinite(affordable_installment):
        raise ValueError("La cuota debe ser finita")
    if affordable_installment <= 0:
        raise ValueError("no aplica reprogramación: el cliente no puede pagar")
    rate = monthly_rate(annual_rate)
    if affordable_installment <= outstanding_principal * rate:
        raise ValueError("no aplica reprogramación: la cuota no cubre los intereses del mes")
    minimum = fixed_installment(outstanding_principal, annual_rate, max_term_months)
    if affordable_installment < minimum and abs(affordable_installment - minimum) >= 1e-9:
        minimum_cents = ceil(minimum * 100) / 100
        raise ValueError(
            f"El plazo supera {max_term_months} meses; la cuota mínima para ese plazo "
            f"es S/ {minimum_cents:.2f}"
        )
    periods = (
        -log1p(-outstanding_principal * rate / affordable_installment) / log1p(rate)
        if rate
        else outstanding_principal / affordable_installment
    )
    # Evita un mes residual por error de coma flotante en un plazo entero exacto.
    term = max(1, ceil(periods - 1e-10))
    return _build(
        "reschedule", outstanding_principal, annual_rate, affordable_installment, term, start_month
    )


def refinance(
    total_debt: float,
    annual_rate: float,
    term_months: int,
    start_month: date,
    grace_months: int = 0,
    grace_kind: GraceType = "full",
) -> RestructuringOption:
    """Simula un crédito nuevo cuyo plazo incluye hasta tres meses iniciales de gracia."""
    _validate(total_debt, annual_rate, term_months)
    if type(grace_months) is not int or not 0 <= grace_months <= 3:
        raise ValueError("La gracia debe ser un número entero entre 0 y 3 meses")
    if grace_months >= term_months:
        raise ValueError(
            "El plazo debe incluir al menos un mes de amortización después de la gracia"
        )
    if grace_kind not in ("full", "partial"):
        raise ValueError("El tipo de gracia debe ser full (total) o partial (parcial)")
    financed = (
        total_debt * (1 + monthly_rate(annual_rate)) ** grace_months
        if grace_kind == "full"
        else total_debt
    )
    payment = fixed_installment(financed, annual_rate, term_months - grace_months)
    return _build(
        "refinance",
        total_debt,
        annual_rate,
        payment,
        term_months,
        start_month,
        grace_months,
        grace_kind,
    )


def simulate_restructuring(
    outstanding_principal: float,
    total_debt: float,
    annual_rate: float,
    affordable_installment: float,
    refinance_term_months: int,
    start_month: date,
    grace_months: int = 0,
    grace_kind: GraceType = "full",
) -> list[RestructuringOption]:
    """Compara opciones e indica por qué la reprogramación no aplica cuando corresponde."""
    refinanced = refinance(
        total_debt, annual_rate, refinance_term_months, start_month, grace_months, grace_kind
    )
    try:
        rescheduled = reschedule(
            outstanding_principal, annual_rate, affordable_installment, start_month
        )
    except ValueError as exc:
        return [
            replace(
                refinanced, notices=[*refinanced.notices, f"Reprogramación no disponible: {exc}"]
            )
        ]
    return [rescheduled, refinanced]
