"""Vista de planificación para el gerente de negocios y los gerentes regionales."""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.auth import require_manager
from app.api.deps import (
    ContextDep,
    DataNoticesDep,
    EnfenDep,
    ParametersDep,
    PortfolioDep,
    PortfolioNoticesDep,
    RainConfirmationsDep,
)
from app.api.rain import rain_model
from app.api.responses import FORBIDDEN, error
from app.datasets.zone_rainfall_current import rain_for
from app.domain.planning import plan_zones as plan
from app.schemas.common import CatalogId, RequestMonth
from app.schemas.planning import PlanningResponse, PlanningRow

# Vista de gerencia: supervisores y gerentes (api/auth.py).
router = APIRouter(
    prefix="/planning",
    tags=["planning"],
    dependencies=[Depends(require_manager)],
    responses=FORBIDDEN,
)

_LIMA = ZoneInfo("America/Lima")


@router.get("/zones", responses=error(status.HTTP_404_NOT_FOUND, "Zona desconocida"))
def plan_zones(
    portfolio: PortfolioDep,
    ctx: ContextDep,
    enfen: EnfenDep,
    p: ParametersDep,
    data_notices: DataNoticesDep,
    portfolio_notices: PortfolioNoticesDep,
    rain: RainConfirmationsDep,
    start: Annotated[
        RequestMonth | None, Query(description="Primer mes; por defecto, el actual")
    ] = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    zone: Annotated[CatalogId | None, Query(description="Filtrar una zona")] = None,
) -> PlanningResponse:
    """Riesgo por zona × mes, cartera expuesta y ajuste sugerido de metas y cobranza.

    Usa la cartera vigente y el estado ENFEN actual. Las fórmulas de metas y cobranza
    son supuestos a calibrar con la Caja. `rain_confirmations` agrega, por zona, la lluvia
    de la temporada frente a lo normal (CHIRPS): es informativa y no cambia `risk` ni las
    metas.
    """
    if start is None:
        today = datetime.now(tz=_LIMA)
        start = f"{today.year:04d}-{today.month:02d}"
    if zone is not None and zone not in ctx.zone_exposure:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Zona desconocida: {zone!r}")

    current_status = enfen.current().status
    loans = [loan for loan in portfolio if zone is None or loan.zone == zone]
    year, month = (int(x) for x in start.split("-"))
    rows = plan(loans, current_status, ctx, p, date(year, month, 1), months)
    rain_day = datetime.now(tz=_LIMA).date()
    signals = {
        z: model
        for z in sorted(ctx.zone_exposure)
        if (zone is None or z == zone)
        and (model := rain_model(rain_for(rain, z, rain_day))) is not None
    }
    return PlanningResponse(
        enfen_status=current_status,
        start=start,
        rows=[
            PlanningRow(
                zone=r.zone,
                month=r.month,
                risk=round(r.risk, 4),
                exposed_portfolio=round(r.exposed_portfolio, 2),
                lending_target_factor=round(r.lending_target_factor, 2),
                collection_weight=round(r.collection_weight, 2),
            )
            for r in rows
            if zone is None or r.zone == zone
        ],
        rain_confirmations=signals,
        notices=[
            "Metas y cobranza: fórmulas propuestas, a calibrar con la Caja.",
            *portfolio_notices,
            *data_notices,
        ],
    )
