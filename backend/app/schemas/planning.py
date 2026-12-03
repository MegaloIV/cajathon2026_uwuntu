"""Esquemas de la vista de planificación para gerentes regionales."""

from pydantic import Field

from app.domain.contract import EnfenStatus
from app.schemas.common import Month, OutputModel, Probability, Soles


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
    notices: list[str]
