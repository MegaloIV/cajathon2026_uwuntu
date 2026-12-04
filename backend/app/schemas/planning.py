"""Esquemas de la vista de planificación para gerentes regionales."""

from typing import Literal

from pydantic import Field

from app.domain.contract import EnfenStatus
from app.schemas.common import Month, OutputModel, Probability, Soles
from app.schemas.rain import RainConfirmationModel


class PlanningRow(OutputModel):
    zone: str
    month: Month
    risk: Probability = Field(description="Probabilidad de impacto climático en ese mes")
    exposed_portfolio: Soles
    lending_target_factor: float = Field(
        ge=0,
        le=2,
        description="1.0 = meta normal; 0.2 = bajar la meta al 20 %. En un mes de campaña "
        "comercial de la zona no baja de 0.8, salvo riesgo climático muy alto (0.7 o más); "
        "ambos son supuestos por defecto (POLICY_CAMPAIGN_FLOOR, POLICY_VERY_HIGH_RISK)",
    )
    collection_weight: Probability = Field(
        description="Parte del esfuerzo del asesor para cobranza"
    )
    campaign: str | None = Field(
        default=None,
        description="Campaña comercial del mes que aplica a la zona (Navidad, Fiestas Patrias, "
        "Día de la Madre, Campaña escolar), o null. Aplica si los giros de la campaña pesan al "
        "menos el 25 % de la cartera de la zona",
    )
    target_reason: str = Field(
        default="",
        description='Por qué la meta queda así, para mostrar: "Se mantiene por Navidad", '
        '"Baja por lluvias"...',
    )
    base_lending_target: Soles | None = Field(
        default=None,
        description="Meta base mensual de colocación de la zona: colocación media de los "
        "últimos 12 meses de la cartera. null si la zona no tiene colocación registrada",
    )
    suggested_lending_target: Soles | None = Field(
        default=None,
        description="Meta sugerida en soles = `base_lending_target` × `lending_target_factor`; "
        "null sin meta base (el frontend la calcula con la meta base que ingrese el gerente)",
    )


class PlanningResponse(OutputModel):
    enfen_status: EnfenStatus
    start: Month
    rows: list[PlanningRow]
    rain_confirmations: dict[str, RainConfirmationModel] = Field(
        default_factory=dict,
        description="Lluvia de la temporada frente a lo normal (CHIRPS), por zona; solo las "
        "zonas con dato. Informativa: no cambia `risk` ni las metas. Una zona con "
        "`confirmed: true` tiene impacto confirmado por lluvia: contactar primero a sus "
        "clientes. Vacío si no hay dato de la temporada",
    )
    notices: list[str]


CollectionAction = Literal["offer_plan_b", "visit", "call_before_due"]


class CollectionLoanModel(OutputModel):
    """Un crédito de la cobranza prioritaria: sin nombres, DNI ni RUC."""

    loan_id: str = Field(
        description="Id del crédito en la cartera: el uuid de `portfolio_loans` (o de la copia "
        "local); si la cartera no trae ids, uno estable derivado de sus datos. No es el DNI ni "
        "el RUC"
    )
    loan_ref: str = Field(
        description="Referencia corta y legible del crédito, sacada de `loan_id` "
        "(`CR-` y sus 8 primeros caracteres; `-2`, `-3`… si se repite en la lista)"
    )
    business_type: str
    balance: Soles = Field(description="Saldo de capital al inicio del mes")
    installment: Soles = Field(description="Cuota del mes (cronograma fijo)")
    expected_surplus: float = Field(
        description="Excedente esperado del hogar en el mes, ponderado por el estado ENFEN; "
        "puede ser negativo"
    )
    p_shortfall: Probability = Field(
        description="Probabilidad de que la cuota supere el excedente del mes (escenarios "
        "climáticos ponderados por el estado ENFEN)"
    )
    payment_pressure: float = Field(
        ge=0,
        le=10,
        description="Cuota / excedente esperado del mes: 1 = se lleva todo el excedente; tope 10",
    )
    action: CollectionAction = Field(
        description="offer_plan_b: ofrecer el plan B (solo en meses de riesgo de la zona y si "
        "el cliente acepta); visit: visitar; call_before_due: llamar antes del vencimiento"
    )
    reason: str = Field(description="Por qué esa acción, para mostrar")


class CollectionResponse(OutputModel):
    zone: str
    month: Month
    enfen_status: EnfenStatus
    zone_risk: Probability = Field(description="Probabilidad de impacto climático en el mes")
    n_loans: int = Field(ge=0, description="Créditos de la zona con cuota en el mes")
    total_balance: Soles
    loans: list[CollectionLoanModel] = Field(
        description="De más a menos urgente: acción (plan B, visita, llamada), probabilidad "
        "de que la cuota no quepa, presión de pago y saldo. Hasta `limit`"
    )
    notices: list[str]
