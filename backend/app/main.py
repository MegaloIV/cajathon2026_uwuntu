"""Punto de entrada de la API: `uv run uvicorn app.main:app --reload`."""

from fastapi import FastAPI

app = FastAPI(
    title="UWUNTU · Cronogramas que resisten la temporada y el clima",
    version="0.1.0",
)


@app.get("/health", tags=["sistema"])
def health() -> dict[str, str]:
    """Healthcheck para Docker y el VPS."""
    return {"estado": "ok"}
