"""Dependencias compartidas por los endpoints (FastAPI `Depends`)."""

from typing import Annotated

from fastapi import Depends, Request

from app.api.cache import ResultCache
from app.api.portfolio_service import PortfolioService
from app.config import BusinessPolicy, Settings, get_settings
from app.datasets.context import LoadedData
from app.datasets.enfen_status import EnfenStore
from app.datasets.zone_activity import ZoneActivity
from app.datasets.zone_rainfall_current import RainConfirmation
from app.db.evaluations import EvaluationStore, PoolEvaluationStore
from app.db.restructuring import PoolRestructuringStore, RestructuringStore
from app.domain.collection import stable_loan_ids
from app.domain.contract import DataContext, LoanRequest, Parameters, ScheduleResult
from app.schemas.schedules import CommitteeReportResponse


def get_context(request: Request) -> DataContext:
    """DataContext cargado al arrancar (ver main.lifespan)."""
    return request.app.state.context


def get_catalog(request: Request) -> LoadedData:
    """Giros y zonas cargados al arrancar (reales o de demostración)."""
    return request.app.state.catalog


def get_zone_activity(request: Request) -> dict[str, ZoneActivity]:
    """Actividad principal de cada zona (vacío con datos de demostración)."""
    return request.app.state.zone_activity


def get_rain_confirmations(request: Request) -> dict[str, RainConfirmation]:
    """Lluvia de la temporada en curso por zona (vacío sin la tabla del ETL)."""
    return request.app.state.rain_confirmations


def get_portfolio(request: Request) -> list[LoanRequest]:
    """Cartera de créditos vigentes (por ahora, sintética sobre el catálogo cargado)."""
    return request.app.state.portfolio


def get_portfolio_ids(request: Request) -> list[str]:
    """Id de cada crédito de la cartera, en el mismo orden que `get_portfolio`.

    Si la cartera se reemplazó sin sus ids (p. ej. en un test), ids estables derivados.
    """
    portfolio = request.app.state.portfolio
    ids = getattr(request.app.state, "portfolio_ids", None)
    if ids is None or len(ids) != len(portfolio):
        return stable_loan_ids(portfolio)
    return ids


def get_portfolio_notices(request: Request) -> list[str]:
    """Avisos sobre el origen de la cartera (Supabase, copia local o demostración)."""
    return list(request.app.state.portfolio_notices)


def get_enfen(request: Request) -> EnfenStore:
    return request.app.state.enfen


def get_engine_cache(request: Request) -> ResultCache[ScheduleResult]:
    """Caché de los resultados del motor (ver main.lifespan y api/schedules.py)."""
    return request.app.state.engine_cache


def get_report_cache(request: Request) -> ResultCache[CommitteeReportResponse]:
    """Caché del sustento para el comité (se vacía al cambiar el estado ENFEN)."""
    return request.app.state.report_cache


def get_portfolio_service(request: Request) -> PortfolioService:
    """Clientes de la cartera evaluados, con su caché (ver main.lifespan)."""
    return request.app.state.portfolio_service


def get_data_notices(request: Request) -> list[str]:
    """Avisos sobre el origen de los datos (p. ej. si aún son de demostración)."""
    return list(request.app.state.data_notices)


def get_evaluation_store(request: Request) -> EvaluationStore | None:
    """Evaluaciones en Supabase, o None si la API trabaja sin base (OFFLINE_MODE)."""
    pool = getattr(request.app.state, "pool", None)
    return None if pool is None else PoolEvaluationStore(pool)


def get_restructuring_store(request: Request) -> RestructuringStore | None:
    """Solicitudes de reprogramación en Supabase, o None si la API trabaja sin base."""
    pool = getattr(request.app.state, "pool", None)
    return None if pool is None else PoolRestructuringStore(pool)


def parameters_from(settings: Settings) -> Parameters:
    """Los parámetros de la Caja que salen de la configuración."""
    return Parameters(
        late_epsilon=settings.late_epsilon,
        surplus_alpha=settings.surplus_alpha,
        capacity_beta=settings.capacity_beta,
        zone_alert_threshold=settings.zone_alert_threshold,
        total_cost_cap=settings.total_cost_cap,
        seed=settings.seed,
        n_paths=settings.simulation_paths,
    )


def get_parameters(settings: Annotated[Settings, Depends(get_settings)]) -> Parameters:
    return parameters_from(settings)


def get_policy(settings: Annotated[Settings, Depends(get_settings)]) -> BusinessPolicy:
    """Umbrales de negocio (POLICY_*, docs/supuestos-a-validar.md)."""
    return settings.policy


ContextDep = Annotated[DataContext, Depends(get_context)]
EnfenDep = Annotated[EnfenStore, Depends(get_enfen)]
CatalogDep = Annotated[LoadedData, Depends(get_catalog)]
ZoneActivityDep = Annotated[dict[str, ZoneActivity], Depends(get_zone_activity)]
RainConfirmationsDep = Annotated[dict[str, RainConfirmation], Depends(get_rain_confirmations)]
PortfolioDep = Annotated[list[LoanRequest], Depends(get_portfolio)]
PortfolioIdsDep = Annotated[list[str], Depends(get_portfolio_ids)]
PortfolioNoticesDep = Annotated[list[str], Depends(get_portfolio_notices)]
EngineCacheDep = Annotated[ResultCache[ScheduleResult], Depends(get_engine_cache)]
ReportCacheDep = Annotated[ResultCache[CommitteeReportResponse], Depends(get_report_cache)]
PortfolioServiceDep = Annotated[PortfolioService, Depends(get_portfolio_service)]
DataNoticesDep = Annotated[list[str], Depends(get_data_notices)]
ParametersDep = Annotated[Parameters, Depends(get_parameters)]
PolicyDep = Annotated[BusinessPolicy, Depends(get_policy)]
EvaluationStoreDep = Annotated[EvaluationStore | None, Depends(get_evaluation_store)]
RestructuringStoreDep = Annotated[RestructuringStore | None, Depends(get_restructuring_store)]
