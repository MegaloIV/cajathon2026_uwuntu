"""Vista de planificación para el gerente de negocios y los gerentes regionales."""

from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import ContextDep, DataNoticesDep, EnfenDep
from app.datasets.demo import ZONES
from app.domain.contract import EnfenStatus
from app.schemas.common import Month
from app.schemas.planning import PlanningResponse, PlanningRow

router = APIRouter(prefix="/planning", tags=["planning"])

_LIMA = ZoneInfo("America/Lima")
# Mock: cuánto pesa el riesgo climático según el estado ENFEN vigente.
_ENFEN_MULTIPLIER: dict[EnfenStatus, float] = {
    "inactive": 0.6,
    "watch": 1.0,
    "alert": 1.3,
}


def _add_months(year: int, month: int, k: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + k
    return total // 12, total % 12 + 1


@router.get("/zones")
def plan_zones(
    ctx: ContextDep,
    enfen: EnfenDep,
    data_notices: DataNoticesDep,
    start: Annotated[Month | None, Query(description="Primer mes; por defecto, el actual")] = None,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    zone: Annotated[str | None, Query(description="Filtrar una zona")] = None,
) -> PlanningResponse:
    """Riesgo por zona × mes, cartera expuesta y ajuste sugerido de metas y cobranza.

    Mock: fórmula simple sobre el riesgo de demostración hasta que esté
    `plan_zones` del motor (bloque 2).
    """
    if start is None:
        today = datetime.now(tz=_LIMA)
        start = f"{today.year:04d}-{today.month:02d}"
    zones = [z for z in ZONES if zone is None or z.id == zone]
    if not zones:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Zona desconocida: {zone!r}")

    current_status = enfen.current().status
    year, month = (int(x) for x in start.split("-"))
    rows: list[PlanningRow] = []
    for z in zones:
        for k in range(months):
            a, m = _add_months(year, month, k)
            risk = min(
                1.0, float(ctx.zone_monthly_risk[z.id][m - 1]) * _ENFEN_MULTIPLIER[current_status]
            )
            rows.append(
                PlanningRow(
                    zone=z.id,
                    month=f"{a:04d}-{m:02d}",
                    risk=round(risk, 4),
                    exposed_portfolio=round(z.portfolio_balance * risk, 2),
                    lending_target_factor=round(max(0.2, 1.0 - risk), 2),
                    collection_weight=round(min(1.0, 0.2 + 0.6 * risk), 2),
                )
            )
    return PlanningResponse(
        enfen_status=current_status,
        start=start,
        rows=rows,
        notices=[
            "Ajustes ilustrativos: la planificación del motor aún no está conectada.",
            *data_notices,
        ],
    )
