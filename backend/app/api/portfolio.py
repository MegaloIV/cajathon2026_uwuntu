"""Simulación de la cartera con los tres tipos de cronograma."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.auth import CurrentUserDep, require_manager
from app.api.deps import (
    CatalogDep,
    ContextDep,
    DataNoticesDep,
    ParametersDep,
    PortfolioDep,
    PortfolioNoticesDep,
    PortfolioServiceDep,
)
from app.api.region import allows, region_notice, region_zones
from app.api.responses import FORBIDDEN, UNPROCESSABLE
from app.domain.portfolio import aggregate_portfolio
from app.schemas.portfolio import (
    PortfolioResultByType,
    PortfolioSimulationRequest,
    PortfolioSimulationResponse,
)

# Vista de gerencia: solo gerentes (api/auth.py).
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
    p: ParametersDep,
    data_notices: DataNoticesDep,
    portfolio_notices: PortfolioNoticesDep,
    service: PortfolioServiceDep,
    catalog: CatalogDep,
    user: CurrentUserDep,
) -> PortfolioSimulationResponse:
    """% en atraso, refinanciaciones evitadas y VP para la Caja de cada tipo de cronograma.

    Backtest del motor sobre la cartera bajo el escenario elegido. El plan B supone que
    hubo disparador y que el cliente lo aceptó. El motor se corre una vez por cliente (no
    depende del escenario, de las zonas filtradas ni del estado ENFEN); cambiar de
    escenario o de zonas solo vuelve a agregar. El gerente regional ve solo los clientes de
    su región: las zonas de otra región que pida no se cuentan.
    """
    if payload.zones is not None:
        unknown = sorted(set(payload.zones) - set(ctx.zone_exposure))
        if unknown:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Zonas desconocidas: {unknown}"
            )
    outcomes = service.outcomes(portfolio, ctx, p)
    if payload.zones is not None:
        outcomes = [o for o in outcomes if o.zone in payload.zones]
    scope = region_zones(catalog, user)  # gerente regional: solo su región
    outcomes = [o for o in outcomes if allows(scope, o.zone)]
    result = aggregate_portfolio(outcomes, payload.scenario)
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
        notices=[*result.notices, *portfolio_notices, *data_notices, *region_notice(user)],
    )
