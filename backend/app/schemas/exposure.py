"""GeoJSON de exposición por zona (estándar, listo para Leaflet)."""

from typing import Literal

from pydantic import Field

from app.domain.contract import AlertLevel
from app.schemas.common import OutputModel, Probability


class Point(OutputModel):
    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float] = Field(description="[longitud, latitud]")


class ZoneProperties(OutputModel):
    zone: str
    name: str
    exposure: Probability
    risk_level: AlertLevel
    active_companies: int = Field(ge=0, description="SUNAT, agregado por zona")
    pct_portfolio_exposed: Probability


class ZoneFeature(OutputModel):
    type: Literal["Feature"] = "Feature"
    geometry: Point
    properties: ZoneProperties


class ExposureCollection(OutputModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[ZoneFeature]
