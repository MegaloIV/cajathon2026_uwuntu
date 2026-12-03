"""Dependencias compartidas por los endpoints (FastAPI `Depends`)."""

from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.datasets.enfen_status import EnfenStore
from app.domain.contract import DataContext, LoanRequest, Parameters


def get_context(request: Request) -> DataContext:
    """DataContext cargado al arrancar (ver main.lifespan)."""
    return request.app.state.context


def get_portfolio(request: Request) -> list[LoanRequest]:
    """Cartera de créditos vigentes (por ahora, la de demostración)."""
    return request.app.state.portfolio


def get_enfen(request: Request) -> EnfenStore:
    return request.app.state.enfen


def get_data_notices(request: Request) -> list[str]:
    """Avisos sobre el origen de los datos (p. ej. si aún son de demostración)."""
    return list(request.app.state.data_notices)


def get_parameters(settings: Annotated[Settings, Depends(get_settings)]) -> Parameters:
    return Parameters(
        late_epsilon=settings.late_epsilon,
        surplus_alpha=settings.surplus_alpha,
        capacity_beta=settings.capacity_beta,
        zone_alert_threshold=settings.zone_alert_threshold,
        total_cost_cap=settings.total_cost_cap,
        seed=settings.seed,
    )


ContextDep = Annotated[DataContext, Depends(get_context)]
EnfenDep = Annotated[EnfenStore, Depends(get_enfen)]
PortfolioDep = Annotated[list[LoanRequest], Depends(get_portfolio)]
DataNoticesDep = Annotated[list[str], Depends(get_data_notices)]
ParametersDep = Annotated[Parameters, Depends(get_parameters)]
