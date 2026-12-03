"""Dependencias compartidas por los endpoints (FastAPI `Depends`)."""

from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.datasets.context import LoadedData
from app.datasets.enfen_status import EnfenStore
from app.datasets.zone_activity import ZoneActivity
from app.db.evaluations import EvaluationStore, PoolEvaluationStore
from app.domain.contract import DataContext, LoanRequest, Parameters


def get_context(request: Request) -> DataContext:
    """DataContext cargado al arrancar (ver main.lifespan)."""
    return request.app.state.context


def get_catalog(request: Request) -> LoadedData:
    """Giros y zonas cargados al arrancar (reales o de demostración)."""
    return request.app.state.catalog


def get_zone_activity(request: Request) -> dict[str, ZoneActivity]:
    """Actividad principal de cada zona (vacío con datos de demostración)."""
    return request.app.state.zone_activity


def get_portfolio(request: Request) -> list[LoanRequest]:
    """Cartera de créditos vigentes (por ahora, sintética sobre el catálogo cargado)."""
    return request.app.state.portfolio


def get_portfolio_notices(request: Request) -> list[str]:
    """Avisos sobre el origen de la cartera (Supabase, copia local o demostración)."""
    return list(request.app.state.portfolio_notices)


def get_enfen(request: Request) -> EnfenStore:
    return request.app.state.enfen


def get_data_notices(request: Request) -> list[str]:
    """Avisos sobre el origen de los datos (p. ej. si aún son de demostración)."""
    return list(request.app.state.data_notices)


def get_evaluation_store(request: Request) -> EvaluationStore | None:
    """Evaluaciones en Supabase, o None si la API trabaja sin base (OFFLINE_MODE)."""
    pool = getattr(request.app.state, "pool", None)
    return None if pool is None else PoolEvaluationStore(pool)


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
CatalogDep = Annotated[LoadedData, Depends(get_catalog)]
ZoneActivityDep = Annotated[dict[str, ZoneActivity], Depends(get_zone_activity)]
PortfolioDep = Annotated[list[LoanRequest], Depends(get_portfolio)]
PortfolioNoticesDep = Annotated[list[str], Depends(get_portfolio_notices)]
DataNoticesDep = Annotated[list[str], Depends(get_data_notices)]
ParametersDep = Annotated[Parameters, Depends(get_parameters)]
EvaluationStoreDep = Annotated[EvaluationStore | None, Depends(get_evaluation_store)]
