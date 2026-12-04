"""Punto de entrada de la API: `uv run uvicorn app.main:app --reload`."""

import dataclasses
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.agent.llm import create_llm
from app.api.auth import create_authenticator
from app.api.cache import ResultCache
from app.api.deps import parameters_from
from app.api.errors import handle_validation_error
from app.api.portfolio_service import PortfolioService
from app.api.router import api_router
from app.config import Settings, get_settings
from app.datasets.context import load_data
from app.datasets.demo import INITIAL_ENFEN_STATUS, INITIAL_STATUS_DATE, INITIAL_STATUS_SOURCE
from app.datasets.enfen_status import load_enfen_store, read_fallback_status
from app.datasets.portfolio import load_portfolio_entries
from app.datasets.zone_activity import load_zone_activity, zone_seasons
from app.datasets.zone_rainfall_current import load_zone_rainfall_current
from app.db.enfen import CurrentEnfenStatus
from app.db.pool import create_pool

# Si no hay comunicado guardado en data/fallback/ (p. ej. en los tests de la API).
_DEMO_ENFEN = CurrentEnfenStatus(
    status=INITIAL_ENFEN_STATUS,
    expected_magnitude=None,
    source=INITIAL_STATUS_SOURCE,
    issued_on=INITIAL_STATUS_DATE,
)


# Tope de entradas de cada caché (unos pocos KB cada una): memoria acotada por proceso.
ENGINE_CACHE_ENTRIES = 128
REPORT_CACHE_ENTRIES = 128


def _lifespan(settings: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Carga los datos una sola vez al arrancar: nunca en medio de una petición."""
        pool = create_pool(settings)
        data = load_data(settings.data_dir)
        app.state.catalog = data
        # Actividad principal de cada zona (padrón SUNAT); con zonas de demostración no aplica.
        app.state.zone_activity = {} if data.is_demo else load_zone_activity(settings.data_dir)
        # Lluvia de la temporada en curso (CHIRPS): señal informativa, no entra al motor.
        app.state.rain_confirmations, rain_notices = (
            ({}, []) if data.is_demo else load_zone_rainfall_current(settings.data_dir)
        )
        # El motor mezcla la temporada del giro con la de la actividad principal de la zona.
        app.state.context = dataclasses.replace(
            data.context, zone_season=zone_seasons(app.state.zone_activity)
        )
        # Cartera: Supabase, la copia local o la de demostración (datasets/portfolio.py).
        # Los ids van en una lista paralela a la cartera (mismo orden), para la cobranza.
        entries, app.state.portfolio_notices = load_portfolio_entries(pool, settings.data_dir, data)
        app.state.portfolio = [e.loan for e in entries]
        app.state.portfolio_ids = [e.id for e in entries]
        fallback_enfen = read_fallback_status(settings.data_dir) or _DEMO_ENFEN
        app.state.enfen, enfen_notices = load_enfen_store(pool, fallback_enfen)
        # Cachés de resultados repetidos (motor y sustento del comité): ver api/schedules.py.
        app.state.engine_cache = ResultCache(ENGINE_CACHE_ENTRIES)
        app.state.report_cache = ResultCache(REPORT_CACHE_ENTRIES)
        # Cartera evaluada: caché, procesos en paralelo y precálculo (api/portfolio_service.py).
        portfolio_service = PortfolioService(settings.portfolio_workers)
        app.state.portfolio_service = portfolio_service
        app.state.data_notices = [*data.notices, *enfen_notices, *rain_notices]
        app.state.pool = pool
        # Verificador de sesiones de Supabase Auth (None sin SUPABASE_URL: ver api/auth.py).
        app.state.auth = create_authenticator(settings, pool)
        # Cliente del LLM: None sin LLM_API_KEY o con OFFLINE_MODE (respaldos sin LLM).
        llm = create_llm(settings)
        app.state.llm = llm
        if settings.portfolio_precompute:
            portfolio_service.warm(
                app.state.portfolio, app.state.context, parameters_from(settings)
            )
        try:
            yield
        finally:
            portfolio_service.close()
            if pool is not None:
                pool.close()
            if llm is not None:
                llm.close()

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="UWUNTU · Cronogramas que resisten la temporada y el clima",
        version="0.1.0",
        description="API del desafío NEG-01 (Cajathon Caja Trujillo 2026). "
        "Contrato en el README del repositorio, sección 4.",
        lifespan=_lifespan(settings),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.include_router(api_router)
    # Los endpoints usan los mismos Settings con los que se creó la app (los tests los cambian).
    app.dependency_overrides[get_settings] = lambda: settings

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Healthcheck para Docker y el VPS."""
        return {"status": "ok"}

    return app


app = create_app()
