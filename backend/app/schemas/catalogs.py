"""Esquemas de los catálogos de giros y zonas (selectores del frontend)."""

from app.domain.contract import AlertLevel
from app.schemas.common import OutputModel, Probability


class BusinessType(OutputModel):
    id: str
    name: str
    sector: str


class Zone(OutputModel):
    id: str
    name: str
    province: str
    region: str
    exposure: Probability
    risk_level: AlertLevel
