"""Catálogos de giros y zonas para los selectores del frontend."""

from fastapi import APIRouter

from app.datasets.demo import BUSINESS_TYPES, ZONES, risk_level
from app.schemas.catalogs import BusinessType, Zone

router = APIRouter(prefix="/catalogs", tags=["catalogs"])


@router.get("/business-types")
def list_business_types() -> list[BusinessType]:
    """Giros (rubros) disponibles. Mock: giros de demostración."""
    return [BusinessType(id=g.id, name=g.name, sector=g.sector) for g in BUSINESS_TYPES]


@router.get("/zones")
def list_zones() -> list[Zone]:
    """Zonas (distritos) disponibles con su exposición. Mock: zonas de demostración."""
    return [
        Zone(
            id=z.id,
            name=z.name,
            province=z.province,
            region=z.region,
            exposure=z.exposure,
            risk_level=risk_level(z.exposure),
        )
        for z in ZONES
    ]
