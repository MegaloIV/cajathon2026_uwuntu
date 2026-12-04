"""Esquemas de la simulación de la cartera: fijo vs estacional vs estacional + plan B."""

from pydantic import Field, field_validator

from app.domain.contract import Scenario, ScheduleType
from app.schemas.common import (
    MAX_LIST_ZONES,
    UNIQUE_ITEMS,
    CatalogId,
    InputModel,
    OutputModel,
    Probability,
    Soles,
)


class PortfolioSimulationRequest(InputModel):
    scenario: Scenario = "strong_nino"
    zones: list[CatalogId] | None = Field(
        default=None,
        max_length=MAX_LIST_ZONES,
        json_schema_extra=UNIQUE_ITEMS,
        description="Zonas de `/catalogs/zones`, sin repetir (hasta 200); sin filtro: toda la "
        "cartera",
    )

    @field_validator("zones")
    @classmethod
    def _unique_zones(cls, zones: list[str] | None) -> list[str] | None:
        if zones is not None and len(set(zones)) != len(zones):
            raise ValueError("zones tiene zonas repetidas")
        return zones


class PortfolioResultByType(OutputModel):
    kind: ScheduleType
    pct_late: Probability
    refinancings_avoided: int = Field(ge=0, description="Frente al cronograma fijo")
    total_lender_pv: Soles
    pct_payment_pressure: Probability = Field(
        description="Presión de pago media de los clientes: probabilidad de que alguna cuota "
        "supere el excedente de ese mes, sin ahorro previo (riesgo de tener que ruletear)"
    )


class PortfolioSimulationResponse(OutputModel):
    scenario: Scenario
    n_clients: int
    results: list[PortfolioResultByType]
    notices: list[str]
