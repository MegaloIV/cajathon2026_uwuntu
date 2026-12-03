"""Errores de validación que siempre se pueden responder, aunque la entrada traiga NaN.

El JSON de Python acepta `NaN` e `Infinity`, y FastAPI repite la entrada inválida en el
422 (`input`). Al escribir esa respuesta, `json.dumps(allow_nan=False)` falla y el 422 se
vuelve un 500. Este manejador responde el mismo 422, con esos números como texto.
"""

import json
import math
from typing import Any

from fastapi import Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _finite(value: Any) -> Any:  # noqa: ANN401  # recorre el JSON de los errores, de cualquier forma
    """El mismo JSON con `NaN` e `Infinity` como texto ("NaN", "Infinity", "-Infinity")."""
    if isinstance(value, float) and not math.isfinite(value):
        return json.dumps(value)
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_finite(v) for v in value]
    return value


def validation_error_response(exc: RequestValidationError) -> JSONResponse:
    """La respuesta 422 de FastAPI, sin números que el JSON estándar no admite."""
    detail = _finite(jsonable_encoder(exc.errors()))
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": detail}
    )


async def handle_validation_error(_request: Request, exc: Exception) -> Response:
    """Manejador global del 422 (lo registra `main.create_app`)."""
    if not isinstance(exc, RequestValidationError):
        raise exc
    return validation_error_response(exc)
