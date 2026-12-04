"""Simulación de la cartera con los tres tipos de cronograma."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.auth import require_manager
from app.api.deps import (
    ContextDep,
    DataNoticesDep,
    EnfenDep,
    ParametersDep,
    PortfolioDep,
    PortfolioNoticesDep,
)
from app.api.responses import FORBIDDEN, UNPROCESSABLE
from app.domain.portfolio import simulate_portfolio as backtest
from app.schemas.portfolio import (
    PortfolioResultByType,
    PortfolioSimulationRequest,
    PortfolioSimulationResponse,
)

# Vista de gerencia: supervisores y gerentes (api/auth.py).
router = APIRouter(
    prefix="/portfolio",
    tags=["portfolio"],
    dependencies=[Depends(require_manager)],
    responses=FORBIDDEN,
)


@router.post("/simulation", responses=UNPROCESSABLE)
def simulate_portfolio(
    payload: PortfolioSimulationRequest,
    portfolio: PortfolioDep,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    data_notices: DataNoticesDep,
    portfolio_notices: PortfolioNoticesDep,
) -> PortfolioSimulationResponse:
    """% en atraso, refinanciaciones evitadas y VP para la Caja de cada tipo de cronograma.

    Backtest del motor sobre la cartera bajo el escenario elegido, con el estado ENFEN
    vigente. El plan B supone que hubo disparador y que el cliente lo aceptó.
    """
    loans = portfolio
    if payload.zones is not None:
        unknown = sorted(set(payload.zones) - set(ctx.zone_exposure))
        if unknown:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Zonas desconocidas: {unknown}"
            )
        loans = [loan for loan in portfolio if loan.zone in payload.zones]
    result = backtest(loans, payload.scenario, enfen.current().status, ctx, p)
    return PortfolioSimulationResponse(
        scenario=result.scenario,
        n_clients=result.n_clients,
        results=[
            PortfolioResultByType(
                kind=r.kind,
                pct_late=round(r.pct_late, 4),
                refinancings_avoided=r.refinancings_avoided,
                total_lender_pv=round(r.total_lender_pv, 2),
                pct_payment_pressure=round(r.pct_payment_pressure, 4),
            )
            for r in result.results
        ],
        notices=[*result.notices, *portfolio_notices, *data_notices],
    )
