"""Router principal: monta todos los endpoints bajo /api/v1, todos con sesión."""

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api import (
    catalogs,
    enfen,
    evaluations,
    exposure,
    planning,
    portfolio,
    profile,
    restructuring,
    schedules,
)
from app.api.auth import current_user
from app.schemas.common import ErrorResponse

# Tope del cuerpo de cualquier petición: la más grande válida (una conversación de 20 000
# caracteres, escapada en JSON) cabe con holgura. Más que esto se corta con 413 antes de
# leerlo entero ni validarlo.
MAX_BODY_BYTES = 256 * 1024

# Respuestas que puede dar cualquier endpoint de /api/v1 (api/auth.py y el tope del cuerpo).
_COMMON_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_400_BAD_REQUEST: {
        "model": ErrorResponse,
        "description": "El cuerpo no se puede leer (p. ej. no es texto UTF-8)",
    },
    status.HTTP_401_UNAUTHORIZED: {
        "model": ErrorResponse,
        "description": "Sin sesión de Supabase Auth, o vencida o inválida",
    },
    status.HTTP_413_CONTENT_TOO_LARGE: {
        "model": ErrorResponse,
        "description": f"El cuerpo pasa de {MAX_BODY_BYTES // 1024} KiB",
    },
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": "No se pudo verificar la sesión, o el servicio que se necesita no responde",
    },
}

# Toda la API pide sesión de Supabase Auth (salvo AUTH_REQUIRED=false, en local).
api_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(current_user)],
    responses=_COMMON_RESPONSES,
    max_body_size=MAX_BODY_BYTES,
)
for module in (
    enfen,
    catalogs,
    profile,
    schedules,
    evaluations,
    restructuring,
    portfolio,
    planning,
    exposure,
):
    api_router.include_router(module.router)
