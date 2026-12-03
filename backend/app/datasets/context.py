"""Arma el `DataContext` real al arrancar, con los datos que dejan los scripts de ETL.

Cada tabla se busca en este orden:
1. `data/processed/<tabla>.parquet` (salida de los scripts de `scripts/`);
2. `data/fallback/<tabla>.parquet` o `.json` (copia chica versionada, para el VPS y CI);
3. un valor por defecto documentado como supuesto, que se avisa en `notices`.

Si todavía no hay catálogo de giros y zonas (padrón SUNAT), se usa entero el contexto de
demostración de `datasets/demo.py`: mezclar ids de demostración con datos reales daría
respuestas incoherentes.

Tablas que se leen (columnas mínimas):
- business_types: id, name, bcrp_sector
- zones: id, name, province, region, lon, lat, active_companies
- sector_seasonality: sector, month, factor               (scripts/bcrp_sectors.py)
- base_probabilities: scenario, probability                (scripts/icen.py)
- enfen_adjustment: status, scenario, multiplier           (scripts/enfen_bulletins.py)
- shock: scenario, sector, drop                            (scripts/shock_analogs.py)
- zone_exposure: zone, exposure                            (scripts/cenepred.py)
- zone_monthly_risk: zone, month, risk                     (riesgo por zona y mes)
- supplier_business_types: business_type, supplier_business_type  (tabla manual, fallback/)
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.datasets import demo
from app.domain.contract import SCENARIOS, DataContext

logger = logging.getLogger(__name__)

# Supuestos documentados para lo que aún no tiene fuente (se avisan en `notices`).
DEFAULT_EXPOSURE = 0.3  # exposición media: ni baja ni alta, hasta tener la capa de CENEPRED
DEFAULT_SHOCK: dict[str, float] = {
    "normal": 0.0,
    "heavy_rains": 0.15,
    "strong_nino": 0.35,
    "extreme_nino": 0.55,
}
ENFEN_STATUSES = ("inactive", "watch", "alert")


@dataclass(frozen=True)
class CatalogBusinessType:
    id: str
    name: str
    sector: str


@dataclass(frozen=True)
class CatalogZone:
    id: str
    name: str
    province: str
    region: str
    lon: float
    lat: float
    active_companies: int
    exposure: float


@dataclass(frozen=True)
class LoadedData:
    """Lo que la API carga una sola vez al arrancar."""

    context: DataContext
    business_types: tuple[CatalogBusinessType, ...]
    zones: tuple[CatalogZone, ...]
    is_demo: bool
    notices: list[str] = field(default_factory=list)


def read_table(data_dir: Path, name: str) -> pd.DataFrame | None:
    """La tabla procesada, o su copia de respaldo, o None si no hay ninguna."""
    for path in (
        data_dir / "processed" / f"{name}.parquet",
        data_dir / "fallback" / f"{name}.parquet",
        data_dir / "fallback" / f"{name}.json",
    ):
        if not path.is_file():
            continue
        try:
            return pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_json(path)
        except (OSError, ValueError):
            logger.warning("No se pudo leer %s; se prueba la siguiente copia", path, exc_info=True)
    return None


def demo_data() -> LoadedData:
    """El contexto de demostración completo (sin catálogo real todavía)."""
    return LoadedData(
        context=demo.demo_context(),
        business_types=tuple(
            CatalogBusinessType(g.id, g.name, g.sector) for g in demo.BUSINESS_TYPES
        ),
        zones=tuple(
            CatalogZone(
                z.id, z.name, z.province, z.region, z.lon, z.lat, z.active_companies, z.exposure
            )
            for z in demo.ZONES
        ),
        is_demo=True,
        notices=[demo.DEMO_NOTICE],
    )


def _seasonality(
    data_dir: Path, types: tuple[CatalogBusinessType, ...], assumed: list[str]
) -> dict[str, np.ndarray]:
    table = read_table(data_dir, "sector_seasonality")
    by_sector: dict[str, np.ndarray] = {}
    if table is not None:
        for sector, rows in table.groupby("sector"):
            factors = rows.sort_values("month")["factor"].to_numpy(dtype=float)
            if factors.size == 12 and np.all(factors > 0):
                by_sector[str(sector)] = factors / factors.mean()
    flat = [t.id for t in types if t.sector not in by_sector]
    if flat:
        assumed.append(f"temporada plana para {len(flat)} giros sin serie de su sector")
    return {t.id: by_sector.get(t.sector, np.ones(12)) for t in types}


def _shock(
    data_dir: Path, types: tuple[CatalogBusinessType, ...], assumed: list[str]
) -> dict[str, dict[str, float]]:
    table = read_table(data_dir, "shock")
    by_key: dict[tuple[str, str], float] = {}
    if table is not None:
        by_key = {
            (str(s), str(sec)): float(d)
            for s, sec, d in zip(table["scenario"], table["sector"], table["drop"], strict=True)
        }
    else:
        assumed.append("caída del ingreso por escenario")
    return {
        scenario: {t.id: by_key.get((scenario, t.sector), DEFAULT_SHOCK[scenario]) for t in types}
        for scenario in SCENARIOS
    }


def _probabilities(data_dir: Path, assumed: list[str]) -> dict[str, float]:
    table = read_table(data_dir, "base_probabilities")
    if table is None:
        assumed.append("probabilidades base de los escenarios")
        return dict(demo.BASE_PROBABILITIES)
    probs = dict(
        zip(table["scenario"].astype(str), table["probability"].astype(float), strict=True)
    )
    return {s: probs.get(s, 0.0) for s in SCENARIOS}


def _enfen_adjustment(data_dir: Path, assumed: list[str]) -> dict[str, dict[str, float]]:
    table = read_table(data_dir, "enfen_adjustment")
    if table is None:
        assumed.append("ajuste de probabilidades por estado ENFEN")
        return {st: dict(v) for st, v in demo.ENFEN_ADJUSTMENT.items()}
    out: dict[str, dict[str, float]] = {st: dict.fromkeys(SCENARIOS, 1.0) for st in ENFEN_STATUSES}
    for st, sc, m in zip(table["status"], table["scenario"], table["multiplier"], strict=True):
        out.setdefault(str(st), dict.fromkeys(SCENARIOS, 1.0))[str(sc)] = float(m)
    return out


def _exposure(data_dir: Path, zone_ids: list[str], assumed: list[str]) -> dict[str, float]:
    table = read_table(data_dir, "zone_exposure")
    known: dict[str, float] = {}
    if table is not None:
        known = {
            str(z): float(np.clip(e, 0.0, 1.0))
            for z, e in zip(table["zone"], table["exposure"], strict=True)
        }
    missing = [z for z in zone_ids if z not in known]
    if missing:
        assumed.append(f"exposición {DEFAULT_EXPOSURE} en {len(missing)} zonas sin capa de peligro")
    return {z: known.get(z, DEFAULT_EXPOSURE) for z in zone_ids}


def _monthly_risk(
    data_dir: Path, exposure: dict[str, float], assumed: list[str]
) -> dict[str, np.ndarray]:
    table = read_table(data_dir, "zone_monthly_risk")
    known: dict[str, np.ndarray] = {}
    if table is not None:
        for zone, rows in table.groupby("zone"):
            risk = rows.sort_values("month")["risk"].to_numpy(dtype=float)
            if risk.size == 12:
                known[str(zone)] = np.clip(risk, 0.0, 1.0)
    if len(known) < len(exposure):
        assumed.append("lluvias de noviembre a abril × exposición como riesgo mensual")
    return {z: known.get(z, demo.RAIN_PATTERN * e) for z, e in exposure.items()}


def load_data(data_dir: Path) -> LoadedData:
    """`DataContext` y catálogos desde los datos procesados, o los de demostración."""
    types_table = read_table(data_dir, "business_types")
    zones_table = read_table(data_dir, "zones")
    if types_table is None or zones_table is None or types_table.empty or zones_table.empty:
        logger.info("Sin catálogo de giros y zonas en %s: se usa el de demostración", data_dir)
        return demo_data()

    types = tuple(
        CatalogBusinessType(str(i), str(n), str(s))
        for i, n, s in zip(
            types_table["id"], types_table["name"], types_table["bcrp_sector"], strict=True
        )
    )
    assumed: list[str] = []
    zone_ids = [str(z) for z in zones_table["id"]]
    exposure = _exposure(data_dir, zone_ids, assumed)
    zones = tuple(
        CatalogZone(
            id=str(r["id"]),
            name=str(r["name"]),
            province=str(r["province"]),
            region=str(r["region"]),
            lon=float(r["lon"]),
            lat=float(r["lat"]),
            active_companies=int(r.get("active_companies", 0) or 0),
            exposure=exposure[str(r["id"])],
        )
        for r in zones_table.to_dict("records")
    )
    supplier_issues: list[str] = []
    context = DataContext(
        seasonality=_seasonality(data_dir, types, assumed),
        zone_exposure=exposure,
        supplier_business_type=_suppliers(data_dir, types, assumed, supplier_issues),
        shock=_shock(data_dir, types, assumed),
        zone_monthly_risk=_monthly_risk(data_dir, exposure, assumed),
        base_probabilities=_probabilities(data_dir, assumed),
        enfen_adjustment=_enfen_adjustment(data_dir, assumed),
    )
    notices = []
    if assumed:
        notices.append("Supuestos mientras falta la fuente: " + "; ".join(assumed) + ".")
    notices.extend(supplier_issues)
    logger.info("Contexto real: %d giros, %d zonas", len(types), len(zones))
    return LoadedData(
        context=context, business_types=types, zones=zones, is_demo=False, notices=notices
    )


def _suppliers(
    data_dir: Path,
    types: tuple[CatalogBusinessType, ...],
    assumed: list[str],
    issues: list[str],
) -> dict[str, str]:
    """Giro → giro proveedor (contagio) desde la tabla manual; identidad si falta.

    Solo se usan las filas cuyos dos giros están en el catálogo; las demás se avisan.
    """
    identity = {t.id: t.id for t in types}
    table = read_table(data_dir, "supplier_business_types")
    if table is None:
        assumed.append("cada giro es su propio proveedor (sin tabla de proveedores)")
        return identity
    if not {"business_type", "supplier_business_type"} <= set(table.columns):
        issues.append(
            "La tabla de proveedores no tiene las columnas business_type y "
            "supplier_business_type: cada giro queda como su propio proveedor."
        )
        return identity
    links: dict[str, str] = {}
    invalid: list[str] = []
    for giro, supplier in zip(
        table["business_type"].astype(str), table["supplier_business_type"].astype(str), strict=True
    ):
        if giro in identity and supplier in identity and giro not in links:
            links[giro] = supplier
        else:
            invalid.append(f"{giro} ← {supplier}")
    if invalid:
        logger.warning("Filas inválidas en la tabla de proveedores: %s", ", ".join(invalid))
        issues.append(
            f"La tabla de proveedores tiene {len(invalid)} filas inválidas (giro fuera del "
            f"catálogo o repetido), que no se usan: {', '.join(invalid)}."
        )
    return identity | links
