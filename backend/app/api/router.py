"""Router principal: monta todos los endpoints bajo /api/v1, todos con sesión."""

from fastapi import APIRouter, Depends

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

# Toda la API pide sesión de Supabase Auth (salvo AUTH_REQUIRED=false, en local).
api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(current_user)])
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
