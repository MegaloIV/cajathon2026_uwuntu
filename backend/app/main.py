"""Punto de entrada de la API: `uv run uvicorn app.main:app --reload`."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config import Settings, get_settings
from app.datasets.demo import (
    DEMO_NOTICE,
    INITIAL_ENFEN_STATUS,
    INITIAL_STATUS_DATE,
    INITIAL_STATUS_SOURCE,
    demo_context,
    demo_portfolio,
)
from app.datasets.enfen_status import load_enfen_store
from app.db.enfen import CurrentEnfenStatus
from app.db.pool import create_pool

_FALLBACK_ENFEN = CurrentEnfenStatus(
    status=INITIAL_ENFEN_STATUS,
    expected_magnitude=None,
    source=INITIAL_STATUS_SOURCE,
    issued_on=INITIAL_STATUS_DATE,
)


def _lifespan(settings: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Carga los datos una sola vez al arrancar: nunca en medio de una petición."""
        pool = create_pool(settings)
        # Bloque 1: reemplazar por el DataContext real (app/datasets/context.py).
        app.state.context = demo_context()
        app.state.portfolio = demo_portfolio()
        app.state.enfen, enfen_notices = load_enfen_store(pool, _FALLBACK_ENFEN)
        app.state.data_notices = [DEMO_NOTICE, *enfen_notices]
        app.state.pool = pool
        try:
            yield
        finally:
            if pool is not None:
                pool.close()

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
        allow_headers=["*"],
    )
    app.include_router(api_router)
    # Los endpoints usan los mismos Settings con los que se creó la app (los tests los cambian).
    app.dependency_overrides[get_settings] = lambda: settings

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Healthcheck para Docker y el VPS."""
        return {"status": "ok"}

    return app


app = create_app()
