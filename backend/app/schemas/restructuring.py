"""Esquemas del simulador de reprogramación y refinanciamiento (créditos que ya existen)."""

from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from app.domain.contract import GraceType, RestructuringKind, RestructuringOption
from app.domain.restructuring import RepaymentCapacity
from app.schemas.common import (
    MAX_TERM_MONTHS,
    CatalogId,
    InputModel,
    Integer,
    Month,
    MonthlySoles,
    OutputModel,
    RequestMonth,
    Soles,
    round_amount,
)
from app.schemas.profile import ClientProfileModel
from app.schemas.schedules import GracePeriodModel, InstallmentModel


class RestructuringTermsModel(InputModel):
    """Datos del crédito actual y condiciones del refinanciamiento (comunes a las solicitudes)."""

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


class RestructuringRequest(RestructuringTermsModel):
    """Simulación rápida con la cuota pagable ya calculada por el asesor."""

    affordable_installment: MonthlySoles = Field(
        description="Cuota que el cliente puede pagar según la nueva evaluación (0 si no puede)"
    )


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


# ---------------------------------------------------------------------------------
# Solicitudes de reprogramación: el cliente la pide, el asesor la ofrece, el cliente
# acepta o rechaza y el asesor confirma (se emite el contrato nuevo).
# ---------------------------------------------------------------------------------

RestructuringStatus = Literal["requested", "offered", "accepted", "rejected", "confirmed"]
RestructuringAction = Literal["offer", "accept", "reject", "confirm"]

_KIND_LABELS: dict[RestructuringKind, str] = {
    "reschedule": "Reprogramación",
    "refinance": "Refinanciamiento",
}


class RestructuringEvaluationRequest(RestructuringTermsModel):
    """Nueva evaluación del cliente que pide reprogramar: el flujo de caja completo.

    La cuota pagable no se escribe a mano: sale del perfil (ingresos, gastos, otras
    cuotas y meses fuertes, flojos o sin ingreso), con las mismas validaciones que
    `POST /schedules`.
    """

    profile: ClientProfileModel


class RepaymentCapacityModel(OutputModel):
    """De dónde sale la cuota pagable de la nueva evaluación."""

    business_income: float = Field(
        description="Ingreso mensual promedio del negocio en el año (con los meses sin ingreso)"
    )
    household_balance: float = Field(
        description="Otros ingresos del hogar − gastos fijos − cuotas de otros créditos"
    )
    net_surplus: float = Field(description="Saldo neto mensual; puede ser negativo")
    surplus_alpha: float = Field(description="Parte del saldo neto que puede ir a la cuota")
    affordable_installment: Soles = Field(description="Cuota pagable: surplus_alpha × saldo neto")

    @classmethod
    def from_domain(cls, c: RepaymentCapacity) -> "RepaymentCapacityModel":
        return cls(
            business_income=round_amount(c.business_income),
            household_balance=round_amount(c.household_balance),
            net_surplus=round_amount(c.net_surplus),
            surplus_alpha=c.surplus_alpha,
            affordable_installment=round_amount(c.affordable_installment),
        )


class RestructuringEvaluationResponse(OutputModel):
    capacity: RepaymentCapacityModel
    options: list[RestructuringOptionModel] = Field(
        description="Reprogramación (si aplica) y refinanciamiento, con la cuota pagable"
    )


class RestructuringRequestCreate(InputModel):
    """Registrar la solicitud del cliente con la opción elegida (no cambia el crédito aún)."""

    client_requested: bool = Field(
        description="El cliente pidió la reprogramación: obligatorio y siempre true (nunca de "
        "oficio)"
    )
    zone_id: CatalogId = Field(
        description="Zona del negocio (id de `/catalogs`): obligatoria; define qué gerente "
        "regional ve la solicitud",
        examples=["el_porvenir"],
    )
    overindebtedness_checked: bool = Field(
        default=False,
        description="El asesor ya revisó la central de riesgos (también se pide al confirmar)",
    )
    evaluation: RestructuringEvaluationRequest
    chosen_kind: RestructuringKind = Field(
        description="Opción que se ofrecerá: reschedule (reprogramar) o refinance (refinanciar)"
    )
    note: str | None = Field(
        default=None, max_length=500, description="Nota opcional (sin nombres, DNI ni RUC)"
    )

    @model_validator(mode="after")
    def _client_asked(self) -> Self:
        if not self.client_requested:
            raise ValueError(
                "Solo se reprograma si el cliente lo solicita: marca que el cliente lo pidió"
            )
        return self


class RestructuringActionRequest(InputModel):
    """Lo que hizo el asesor o lo que decidió el cliente."""

    action: RestructuringAction = Field(
        description="offer: el asesor envía la simulación; accept/reject: respuesta del "
        "cliente; confirm: el asesor confirma tras revisar la central de riesgos y se emite "
        "el contrato nuevo",
        examples=["offer"],
    )
    note: str | None = Field(
        default=None, max_length=500, description="Nota opcional (sin nombres, DNI ni RUC)"
    )
    overindebtedness_checked: bool = Field(
        default=False,
        description="Obligatorio en true para confirm: revisó en la central de riesgos que el "
        "cliente no tomó créditos en otras entidades (sobreendeudamiento)",
    )

    @model_validator(mode="after")
    def _checked_before_confirm(self) -> Self:
        if self.action == "confirm" and not self.overindebtedness_checked:
            raise ValueError(
                "Antes de confirmar, revisa la central de riesgos (sobreendeudamiento) y "
                "márcalo como revisado"
            )
        return self


class RestructuringChangeModel(OutputModel):
    from_status: RestructuringStatus | None = Field(description="null en el alta de la solicitud")
    to_status: RestructuringStatus
    changed_by: UUID | None = Field(
        description="Usuario que hizo el cambio; null solo con AUTH_REQUIRED=false"
    )
    note: str | None
    changed_at: datetime


class RestructuringContractModel(OutputModel):
    """Resumen del contrato nuevo que se emite al confirmar."""

    contract_number: str
    kind: RestructuringKind
    issued_on: date
    amount: Soles = Field(
        description="Saldo de capital reprogramado o deuda total que se refinancia"
    )
    annual_rate: float = Field(description="TEA en decimales")
    term_months: int
    regular_installment: Soles
    grace_period: GracePeriodModel | None
    first_month: Month
    last_month: Month
    client_total_cost: Soles
    installments: list[InstallmentModel]
    text: str = Field(description="Condiciones en español, listas para leer al cliente")

    @classmethod
    def build(
        cls,
        contract_number: str,
        issued_on: date,
        evaluation: RestructuringTermsModel,
        option: RestructuringOptionModel,
    ) -> "RestructuringContractModel":
        amount = (
            evaluation.outstanding_principal
            if option.kind == "reschedule"
            else evaluation.total_debt
        )
        first, last = option.installments[0].month, option.installments[-1].month
        grace = option.grace_period
        grace_text = (
            f" Incluye {len(grace.months)} mes(es) de gracia "
            f"{'solo de intereses' if grace.kind == 'partial' else 'total'} "
            f"({', '.join(grace.months)})."
            if grace
            else " Sin período de gracia."
        )
        text = (
            f"Contrato {contract_number} ({_KIND_LABELS[option.kind]}), emitido el "
            f"{issued_on:%d/%m/%Y}. Monto: S/ {amount:,.2f} a una TEA de "
            f"{evaluation.annual_rate * 100:.2f} %, en {option.term_months} cuotas mensuales "
            f"de S/ {option.regular_installment:,.2f} (la última ajusta el saldo), del "
            f"{first} al {last}.{grace_text} Costo total para el cliente: "
            f"S/ {option.client_total_cost:,.2f}. Aceptado por el cliente a su solicitud; "
            "central de riesgos revisada."
        )
        return cls(
            contract_number=contract_number,
            kind=option.kind,
            issued_on=issued_on,
            amount=round_amount(amount),
            annual_rate=evaluation.annual_rate,
            term_months=option.term_months,
            regular_installment=option.regular_installment,
            grace_period=grace,
            first_month=first,
            last_month=last,
            client_total_cost=option.client_total_cost,
            installments=option.installments,
            text=text,
        )


class RestructuringRequestSummary(OutputModel):
    """Una solicitud en la lista de recientes."""

    id: UUID
    advisor_id: UUID | None
    advisor_name: str | None = Field(
        description="Nombre del asesor (perfiles.nombre), para el gerente; null si su perfil "
        "no tiene nombre (mostrar el id corto). Es dato del personal de la Caja: nunca va al LLM"
    )
    advisor_agency: str | None = Field(
        description="Agencia del asesor (perfiles.agencia); null si no la tiene"
    )
    created_at: datetime
    zone_id: str | None = Field(
        description="Zona del negocio; null solo en las solicitudes anteriores al 04/12/2026"
    )
    zone_name: str | None = Field(description="Nombre de la zona; null si no tiene zona")
    region: str | None = Field(description="Región de la zona; null si no tiene zona")
    status: RestructuringStatus
    kind: RestructuringKind
    regular_installment: Soles
    term_months: int
    contract_number: str | None


class RestructuringRequestList(OutputModel):
    requests: list[RestructuringRequestSummary] = Field(
        description="Las más recientes primero (asesor: las suyas; gerente: todas; gerente "
        "regional: las de zonas de su región)"
    )
    region: str | None = Field(
        default=None,
        description="Región a la que se limitó la lista (gerente regional); null si no se limitó",
    )


class RestructuringRequestDetail(RestructuringRequestSummary):
    client_requested: bool
    overindebtedness_checked: bool
    evaluation: RestructuringEvaluationRequest
    capacity: RepaymentCapacityModel
    chosen_option: RestructuringOptionModel
    allowed_actions: list[RestructuringAction] = Field(
        description="Acciones válidas desde el estado actual (para habilitar los botones)"
    )
    over_indebtedness_reminder: str | None = Field(
        description="Recordatorio de revisar la central de riesgos; con la solicitud aceptada"
    )
    contract: RestructuringContractModel | None = Field(
        description="Contrato nuevo; solo cuando está confirmada"
    )
    history: list[RestructuringChangeModel] = Field(
        description="Cambios, del más antiguo al último (el primero es el alta)"
    )
