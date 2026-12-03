"""Router principal: monta todos los endpoints bajo /api/v1."""

from fastapi import APIRouter

from app.api import catalogs, enfen, exposure, planning, portfolio, profile, schedules

api_router = APIRouter(prefix="/api/v1")
for module in (enfen, catalogs, profile, schedules, portfolio, planning, exposure):
    api_router.include_router(module.router)
