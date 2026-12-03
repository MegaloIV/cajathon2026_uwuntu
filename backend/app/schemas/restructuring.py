"""Esquemas del simulador de reprogramación y refinanciamiento (créditos que ya existen)."""

from datetime import date
from typing import Self

from pydantic import Field, model_validator

from app.domain.contract import GraceType, RestructuringKind, RestructuringOption
from app.schemas.common import (
    MAX_TERM_MONTHS,
    InputModel,
    Integer,
    MonthlySoles,
    OutputModel,
    RequestMonth,
    Soles,
    round_amount,
)
from app.schemas.schedules import GracePeriodModel, InstallmentModel


class RestructuringRequest(InputModel):
    outstanding_principal: float = Field(
        gt=0, le=1_000_000, description="Saldo de capital del crédito actual (para reprogramar)"
    )
    total_debt: float = Field(
        gt=0,
        le=1_000_000,
        description="Toda la deuda que entra al refinanciamiento (saldo, intereses y cuotas "
        "vencidas)",
    )
    annual_rate: float = Field(
        gt=0, lt=3, description="Tasa efectiva anual en decimales (0.35 = 35 %)"
    )
    affordable_installment: MonthlySoles = Field(
        description="Cuota que el cliente puede pagar según la nueva evaluación (0 si no puede)"
    )
    refinance_term_months: Integer = Field(
        ge=1, le=MAX_TERM_MONTHS, description="Plazo del refinanciamiento"
    )
    start_month: RequestMonth
    grace_months: Integer = Field(default=0, ge=0, le=3, description="Gracia del refinanciamiento")
    grace_kind: GraceType = Field(
        default="full", description="full: no paga; partial: paga solo intereses"
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.total_debt < self.outstanding_principal:
            raise ValueError("La deuda total no puede ser menor que el saldo de capital")
        if self.grace_months >= self.refinance_term_months:
            raise ValueError("El plazo debe tener al menos un mes de pago después de la gracia")
        return self

    def start_date(self) -> date:
        year, month = (int(x) for x in self.start_month.split("-"))
        return date(year, month, 1)


class RestructuringOptionModel(OutputModel):
    """Alternativa simulada: no cambia el crédito hasta que el cliente la acepte."""

    kind: RestructuringKind = Field(description="reschedule: reprogramar; refinance: refinanciar")
    installments: list[InstallmentModel]
    term_months: int
    regular_installment: Soles
    grace_period: GracePeriodModel | None
    client_total_cost: Soles
    lender_pv: Soles = Field(description="Valor presente para la Caja")
    recovery_time_months: int | None = Field(
        description="Mes en que la Caja recupera la mitad de lo prestado en valor presente"
    )
    notices: list[str]

    @classmethod
    def from_domain(cls, o: RestructuringOption) -> "RestructuringOptionModel":
        return cls(
            kind=o.kind,
            installments=[
                InstallmentModel(month=m, amount=round_amount(x), interest_only=io)
                for m, x, io in o.installments
            ],
            term_months=o.term_months,
            regular_installment=round_amount(o.regular_installment),
            grace_period=GracePeriodModel.from_domain(o.grace_period) if o.grace_period else None,
            client_total_cost=round_amount(o.client_total_cost),
            lender_pv=round_amount(o.lender_pv),
            recovery_time_months=o.recovery_time_months,
            notices=o.notices,
        )


class RestructuringResponse(OutputModel):
    options: list[RestructuringOptionModel] = Field(
        description="Reprogramación (si aplica) y refinanciamiento, para comparar"
    )
