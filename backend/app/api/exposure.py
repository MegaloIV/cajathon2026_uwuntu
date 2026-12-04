"""Mapa de exposición por zona (GeoJSON)."""

from collections import defaultdict

from fastapi import APIRouter

from app.api.auth import CurrentUserDep
from app.api.deps import CatalogDep, PortfolioDep
from app.api.region import allows, region_zones
from app.datasets.demo import risk_level
from app.schemas.exposure import ExposureCollection, Point, ZoneFeature, ZoneProperties

router = APIRouter(tags=["exposure"])


@router.get("/exposure")
def exposure_map(
    catalog: CatalogDep, portfolio: PortfolioDep, user: CurrentUserDep
) -> ExposureCollection:
    """GeoJSON por zona: exposición, empresas activas y % de cartera expuesta.

    Cada zona es un punto en el centro del distrito. `pct_portfolio_exposed` es la parte
    del monto de la cartera que está en la zona, por su exposición. El gerente regional ve
    solo las zonas de su región, y el % se calcula sobre la cartera de su región.
    """
    scope = region_zones(catalog, user)  # gerente regional: solo su región
    amount_by_zone: dict[str, float] = defaultdict(float)
    for loan in portfolio:
        if allows(scope, loan.zone):
            amount_by_zone[loan.zone] += loan.amount
    total = sum(amount_by_zone.values()) or 1.0
    return ExposureCollection(
        features=[
            ZoneFeature(
                geometry=Point(coordinates=(z.lon, z.lat)),
                properties=ZoneProperties(
                    zone=z.id,
                    name=z.name,
                    exposure=z.exposure,
                    risk_level=risk_level(z.exposure),
                    active_companies=z.active_companies,
                    pct_portfolio_exposed=round(amount_by_zone[z.id] * z.exposure / total, 4),
                ),
            )
            for z in catalog.zones
            if allows(scope, z.id)
        ]
    )
