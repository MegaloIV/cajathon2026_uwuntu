"""Router principal: monta todos los endpoints bajo /api/v1."""

from fastapi import APIRouter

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

api_router = APIRouter(prefix="/api/v1")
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
