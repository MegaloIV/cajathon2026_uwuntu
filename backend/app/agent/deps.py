"""Dependencia de FastAPI para el cliente del LLM creado al arrancar (ver main.lifespan)."""

from typing import Annotated

from fastapi import Depends, Request

from app.agent.llm import LLM


def get_llm(request: Request) -> LLM | None:
    """Cliente del LLM, o `None` si no hay `LLM_API_KEY` o `OFFLINE_MODE=true`."""
    return getattr(request.app.state, "llm", None)


LLMDep = Annotated[LLM | None, Depends(get_llm)]
