"""Mapa de exposición por zona (GeoJSON)."""

from fastapi import APIRouter

from app.datasets.demo import ZONES, risk_level
from app.schemas.exposure import ExposureCollection, Point, ZoneFeature, ZoneProperties

router = APIRouter(tags=["exposure"])


@router.get("/exposure")
def exposure_map() -> ExposureCollection:
    """GeoJSON por zona: exposición, empresas activas y % de cartera expuesta.

    Mock: zonas de demostración como puntos en el centro aproximado de cada distrito.
    """
    total = sum(z.portfolio_balance for z in ZONES)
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
                    pct_portfolio_exposed=round(z.portfolio_balance * z.exposure / total, 4),
                ),
            )
            for z in ZONES
        ]
    )
