"""Punto de entrada de la API: `uv run uvicorn app.main:app --reload`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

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
)
from app.datasets.enfen_status import CurrentEnfenStatus, EnfenStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Carga los datos una sola vez al arrancar: nunca en medio de una petición."""
    # Bloque 1: reemplazar por el DataContext real (app/datasets/context.py).
    app.state.context = demo_context()
    app.state.data_notices = [DEMO_NOTICE]
    app.state.enfen = EnfenStore(
        CurrentEnfenStatus(
            status=INITIAL_ENFEN_STATUS,
            expected_magnitude=None,
            source=INITIAL_STATUS_SOURCE,
            issued_on=INITIAL_STATUS_DATE,
        )
    )
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="UWUNTU · Cronogramas que resisten la temporada y el clima",
        version="0.1.0",
        description="API del desafío NEG-01 (Cajathon Caja Trujillo 2026). "
        "Contrato en el README del repositorio, sección 4.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Healthcheck para Docker y el VPS."""
        return {"status": "ok"}

    return app


app = create_app()
