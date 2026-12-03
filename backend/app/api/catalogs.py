"""Catálogos de giros y zonas para los selectores del frontend."""

from fastapi import APIRouter

from app.api.deps import CatalogDep
from app.datasets.demo import risk_level
from app.schemas.catalogs import BusinessType, Zone

router = APIRouter(prefix="/catalogs", tags=["catalogs"])


@router.get("/business-types")
def list_business_types(catalog: CatalogDep) -> list[BusinessType]:
    """Giros (rubros) disponibles, con el sector del BCRP que da su temporada."""
    return [BusinessType(id=g.id, name=g.name, sector=g.sector) for g in catalog.business_types]


@router.get("/zones")
def list_zones(catalog: CatalogDep) -> list[Zone]:
    """Zonas (distritos) disponibles con su exposición a lluvias e inundaciones."""
    return [
        Zone(
            id=z.id,
            name=z.name,
            province=z.province,
            region=z.region,
            exposure=z.exposure,
            risk_level=risk_level(z.exposure),
        )
        for z in catalog.zones
    ]
