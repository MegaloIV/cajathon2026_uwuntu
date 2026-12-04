"""Alcance por región: el gerente regional ve solo las zonas de su región.

La región sale de `public.perfiles.region` (api/auth.py). Con `region` null (gerente de
negocios, o asesor) no se filtra nada.
"""

from app.api.auth import CurrentUser
from app.datasets.context import LoadedData


def region_zones(catalog: LoadedData, user: CurrentUser) -> set[str] | None:
    """Ids de las zonas de la región del usuario; None si ve todas."""
    if user.region is None:
        return None
    return {z.id for z in catalog.zones if z.region == user.region}


def region_notice(user: CurrentUser) -> list[str]:
    """Aviso para la respuesta cuando los datos se limitan a una región."""
    if user.region is None:
        return []
    return [f"Solo se muestran las zonas de tu región: {user.region}."]


def allows(zones: set[str] | None, zone: str) -> bool:
    """La zona está al alcance del usuario (`zones` None: todas)."""
    return zones is None or zone in zones
