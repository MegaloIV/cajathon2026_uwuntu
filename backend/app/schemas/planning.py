"""Esquemas de la vista de planificación para gerentes regionales."""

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
        ge=0, le=2, description="1.0 = meta normal; 0.2 = bajar la meta al 20 %"
    )
    collection_weight: Probability = Field(
        description="Parte del esfuerzo del asesor para cobranza"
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
