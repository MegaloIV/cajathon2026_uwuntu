"""Simulación de la cartera con los tres tipos de cronograma."""

from fastapi import APIRouter

from app.api.deps import DataNoticesDep
from app.domain.contract import Scenario, ScheduleType
from app.schemas.portfolio import (
    PortfolioResultByType,
    PortfolioSimulationRequest,
    PortfolioSimulationResponse,
)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])

# Mock: % en atraso del cronograma fijo por escenario; el estacional y el plan B lo reducen.
_FIXED_LATE_RATE: dict[Scenario, float] = {
    "normal": 0.06,
    "heavy_rains": 0.14,
    "strong_nino": 0.27,
    "extreme_nino": 0.41,
}
_N_CLIENTS = 450
_PORTFOLIO_PV = 6_750_000.0


@router.post("/simulation")
def simulate_portfolio(
    payload: PortfolioSimulationRequest, data_notices: DataNoticesDep
) -> PortfolioSimulationResponse:
    """% en atraso, refinanciaciones evitadas y VP para la Caja de cada tipo de cronograma.

    Mock: cifras ilustrativas hasta que esté el backtest del motor (bloque 2).
    """
    fixed = _FIXED_LATE_RATE[payload.scenario]
    reduction: dict[ScheduleType, float] = {
        "fixed": 1.0,
        "seasonal": 0.70,
        "seasonal_plan_b": 0.35,
    }
    results = [
        PortfolioResultByType(
            kind=kind,
            pct_late=round(fixed * factor, 4),
            refinancings_avoided=round(_N_CLIENTS * fixed * (1 - factor)),
            total_lender_pv=_PORTFOLIO_PV,
        )
        for kind, factor in reduction.items()
    ]
    return PortfolioSimulationResponse(
        scenario=payload.scenario,
        n_clients=_N_CLIENTS,
        results=results,
        notices=[
            "Cifras ilustrativas: el backtest de la cartera aún no está conectado.",
            *data_notices,
        ],
    )
