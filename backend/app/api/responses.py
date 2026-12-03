"""Respuestas de error documentadas en el OpenAPI, para que el frontend sepa cuáles esperar."""

from typing import Any

from fastapi import status

from app.schemas.common import ErrorResponse, UnprocessableResponse

Responses = dict[int | str, dict[str, Any]]

# Endpoints que traducen un `ValueError` del motor a 422 con un texto, además de los 422 de
# validación de FastAPI (con una lista): el esquema documenta las dos formas.
UNPROCESSABLE: Responses = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {
        "model": UnprocessableResponse,
        "description": "Entrada inválida: no pasa la validación o el motor la rechaza",
    }
}

# Vistas de gerencia (api/auth.py: require_manager).
FORBIDDEN: Responses = {
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "El rol del usuario no tiene acceso: es para supervisores y gerentes",
    }
}


def error(code: int, description: str) -> Responses:
    """Una respuesta de error con `detail` en español."""
    return {code: {"model": ErrorResponse, "description": description}}
