"""Estado ENFEN y probabilidades de los escenarios."""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from app.api.auth import ManagerDep
from app.api.deps import ContextDep, EnfenDep
from app.api.responses import FORBIDDEN
from app.db.enfen import CurrentEnfenStatus
from app.domain.scenarios import scenario_probabilities
from app.schemas.enfen import EnfenStatusResponse, EnfenStatusUpdate, ScenariosResponse

router = APIRouter(tags=["enfen"])
logger = logging.getLogger(__name__)

_LIMA = ZoneInfo("America/Lima")


def _response(v: CurrentEnfenStatus) -> EnfenStatusResponse:
    return EnfenStatusResponse(
        status=v.status,
        expected_magnitude=v.expected_magnitude,
        source=v.source,
        issued_on=v.issued_on,
        changed_in_demo=v.changed_in_demo,
    )


@router.get("/enfen/status")
def get_status(enfen: EnfenDep) -> EnfenStatusResponse:
    """Estado ENFEN vigente: inactive (no activo), watch (vigilancia) o alert (alerta)."""
    return _response(enfen.current())


@router.put("/enfen/status", responses=FORBIDDEN)
def update_status(
    change: EnfenStatusUpdate, enfen: EnfenDep, user: ManagerDep
) -> EnfenStatusResponse:
    """**Demo:** fuerza el estado ENFEN; los cálculos siguientes ya lo usan.

    Solo supervisores y gerentes: cambia los resultados de todos los asesores.
    """
    today = datetime.now(tz=_LIMA).date()
    logger.info("Estado ENFEN cambiado a %s por %s (%s)", change.status, user.id, user.role)
    return _response(enfen.update(change.status, change.expected_magnitude, today))


@router.get("/scenarios")
def get_scenarios(enfen: EnfenDep, ctx: ContextDep) -> ScenariosResponse:
    """Probabilidades de los 4 escenarios climáticos según el estado ENFEN vigente."""
    status = enfen.current().status
    return ScenariosResponse(
        enfen_status=status,
        probabilities=scenario_probabilities(status, ctx),  # pyright: ignore[reportArgumentType]
    )
