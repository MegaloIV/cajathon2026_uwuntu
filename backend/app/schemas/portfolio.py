"""Esquemas de la simulación de la cartera: fijo vs estacional vs estacional + plan B."""

from pydantic import Field

from app.domain.contract import Scenario, ScheduleType
from app.schemas.common import InputModel, OutputModel, Probability, Soles


class PortfolioSimulationRequest(InputModel):
    scenario: Scenario = "strong_nino"
    zones: list[str] | None = Field(default=None, description="Sin filtro: toda la cartera")


class PortfolioResultByType(OutputModel):
    kind: ScheduleType
    pct_late: Probability
    refinancings_avoided: int = Field(ge=0, description="Frente al cronograma fijo")
    total_lender_pv: Soles


class PortfolioSimulationResponse(OutputModel):
    scenario: Scenario
    n_clients: int
    results: list[PortfolioResultByType]
    notices: list[str]
