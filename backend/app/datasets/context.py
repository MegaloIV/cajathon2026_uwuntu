"""Arma el `DataContext` real al arrancar, con los datos que dejan los scripts de ETL.

Cada tabla se busca en este orden:
1. `data/processed/<tabla>.parquet` (salida de los scripts de `scripts/`);
2. `data/fallback/<tabla>.parquet` o `.json` (copia chica versionada, para el VPS y CI);
3. un valor por defecto documentado como supuesto, que se avisa en `notices`.

Si todavía no hay catálogo de giros y zonas (padrón SUNAT), se usa entero el contexto de
demostración de `datasets/demo.py`: mezclar ids de demostración con datos reales daría
respuestas incoherentes.

Cada tabla se valida antes de usarla (`datasets/validation.py`): un archivo ilegible pasa a
la copia siguiente; una tabla sin sus columnas, al supuesto por defecto; las filas con datos
faltantes, no numéricos o fuera de rango (NaN, infinitos, negativos, meses fuera de 1..12,
exposición o riesgo fuera de 0..1, escenarios o estados desconocidos) se descartan, y las
repetidas dejan solo la primera. Todo se registra en el log y se avisa en `notices`.

Tablas que se leen (columnas mínimas):
- business_types: id, name, bcrp_sector
- zones: id, name, province, region, lon, lat, active_companies
- sector_seasonality_bayes: sector, month, factor          (scripts/bayes_seasonality.py)
                                                           fuente principal de la temporada;
                                                           si falta o no sirve, la de abajo
- sector_seasonality: sector, month, factor               (scripts/bcrp_sectors.py)
- sector_income_volatility: sector, sigma_month, sigma_year  (scripts/bayes_seasonality.py)
                                                           opcional: sin ella, el motor usa
                                                           sus constantes de volatilidad
- base_probabilities: scenario, probability                (scripts/icen.py)
- enfen_adjustment: status, scenario, multiplier           (scripts/enfen_bulletins.py)
- shock: scenario, sector, drop                            (scripts/shock_analogs.py)
- zone_exposure: zone, exposure                            (scripts/cenepred.py)
- zone_monthly_risk: zone, month, risk                     (riesgo por zona y mes)
- supplier_business_types: business_type, supplier_business_type  (tabla manual, fallback/)
"""

import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd

from app.datasets import demo
from app.datasets.validation import (
    full_years,
    month,
    normalized_factors,
    number,
    text,
    unique_rows,
    valid_rows,
    warn,
)
from app.domain.contract import SCENARIOS, DataContext
from app.domain.simulation import SIGMA_MONTH, SIGMA_YEAR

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
# Factor relativo de volatilidad de un sector, acotado. El tope de 1.5 (antes 2) evita que
# los sectores más ruidosos del BCRP (calzado, pesca) lleguen a ±40 % de variación mensual.
RELATIVE_SIGMA_RANGE = (0.5, 1.5)
MAX_SIGMA = 0.99  # un desvío del log del ingreso de 1 o más no es razonable (lognormal de media 1)
UNREADABLE_NOTICE = (
    "No se pudieron leer los datos procesados ni los de respaldo: se usa el contexto de "
    "demostración."
)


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


def read_table(data_dir: Path, name: str, issues: list[str] | None = None) -> pd.DataFrame | None:
    """La tabla procesada, o su copia de respaldo, o None si no hay ninguna.

    Un archivo ilegible se salta (y se avisa en `issues`, si se pasa).
    """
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
            if issues is not None:
                issues.append(f"No se pudo leer {path.relative_to(data_dir).as_posix()}.")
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


def _sector_factors(data_dir: Path, name: str, issues: list[str]) -> dict[str, np.ndarray]:
    """Sector → 12 factores de la tabla `name` (promedio 1); solo los sectores con serie válida."""
    table = valid_rows(
        read_table(data_dir, name, issues),
        name,
        [text("sector"), month(), number("factor", gt=0)],
        issues,
    )
    if table is None:
        return {}
    series = full_years(table, "sector", "factor", name, issues, accept=_can_normalize)
    return {sector: cast(np.ndarray, normalized_factors(f)) for sector, f in series.items()}


def _seasonality(
    data_dir: Path, types: tuple[CatalogBusinessType, ...], assumed: list[str], issues: list[str]
) -> dict[str, np.ndarray]:
    """Giro → 12 factores de su sector (promedio 1); plana si el sector no tiene serie válida.

    La fuente principal es la temporada bayesiana (`sector_seasonality_bayes`); el sector que
    no esté ahí, o cuya serie no sirva, usa la de `sector_seasonality`.
    """
    by_sector = _sector_factors(data_dir, "sector_seasonality", issues)
    by_sector.update(_sector_factors(data_dir, "sector_seasonality_bayes", issues))
    flat = [t.id for t in types if t.sector not in by_sector]
    if flat:
        assumed.append(f"temporada plana para {len(flat)} giros sin serie de su sector")
    return {t.id: by_sector.get(t.sector, np.ones(12)) for t in types}


def _income_volatility(
    data_dir: Path, types: tuple[CatalogBusinessType, ...], issues: list[str]
) -> dict[str, tuple[float, float]]:
    """Giro → (sigma_month, sigma_year) de su sector; vacío si no hay tabla.

    La tabla trae σ de series agregadas del BCRP, que suman miles de negocios y por eso
    subestiman la volatilidad de uno solo: solo se usa la volatilidad *relativa* entre
    sectores. σ del giro = constante del motor × (σ del sector / promedio de los sectores),
    con ese factor acotado a `RELATIVE_SIGMA_RANGE`.

    Es opcional: sin tabla (o sin la fila del sector) el motor usa sus constantes, y no se
    avisa como supuesto. Las filas con un σ no finito, no positivo o de 1 o más se descartan.
    """
    name = "sector_income_volatility"
    table = valid_rows(
        read_table(data_dir, name, issues),
        name,
        [
            text("sector"),
            number("sigma_month", gt=0.0, le=MAX_SIGMA),
            number("sigma_year", gt=0.0, le=MAX_SIGMA),
        ],
        issues,
    )
    if table is None:
        return {}
    table = unique_rows(table, ["sector"], name, issues)
    month = {str(k): float(v) for k, v in zip(table["sector"], table["sigma_month"], strict=True)}
    year = {str(k): float(v) for k, v in zip(table["sector"], table["sigma_year"], strict=True)}
    lo, hi = RELATIVE_SIGMA_RANGE
    mean_month, mean_year = (
        float(np.mean(list(month.values()))),
        float(np.mean(list(year.values()))),
    )
    by_sector = {
        k: (
            SIGMA_MONTH * min(max(month[k] / mean_month, lo), hi),
            SIGMA_YEAR * min(max(year[k] / mean_year, lo), hi),
        )
        for k in month
    }
    return {t.id: by_sector[t.sector] for t in types if t.sector in by_sector}


def _can_normalize(factors: list[float]) -> bool:
    return normalized_factors(factors) is not None


def _shock(
    data_dir: Path, types: tuple[CatalogBusinessType, ...], assumed: list[str], issues: list[str]
) -> dict[str, dict[str, float]]:
    """Escenario → giro → caída del ingreso (0..1); el supuesto por defecto si falta."""
    table = valid_rows(
        read_table(data_dir, "shock", issues),
        "shock",
        [text("scenario", SCENARIOS), text("sector"), number("drop", ge=0.0, le=1.0)],
        issues,
    )
    by_key: dict[tuple[str, str], float] = {}
    if table is not None:
        table = unique_rows(table, ["scenario", "sector"], "shock", issues)
        by_key = {
            (str(s), str(sec)): float(d)
            for s, sec, d in zip(table["scenario"], table["sector"], table["drop"], strict=True)
        }
        by_key = _monotone_shock(by_key, issues)
    else:
        assumed.append("caída del ingreso por escenario")
    return {
        scenario: {t.id: by_key.get((scenario, t.sector), DEFAULT_SHOCK[scenario]) for t in types}
        for scenario in SCENARIOS
    }


def _monotone_shock(
    by_key: dict[tuple[str, str], float], issues: list[str]
) -> dict[tuple[str, str], float]:
    """Caída por (escenario, sector) en máximo acumulado: normal ≤ lluvias ≤ fuerte ≤ extremo.

    Red de seguridad de la regla de `scripts/shock_analogs.py`: una tabla vieja o editada a
    mano no puede dejar que un escenario más severo golpee menos que uno más suave. Lo que
    sube se registra en el log y se avisa en `notices`.
    """
    out = dict(by_key)
    raised: list[str] = []
    for sector in sorted({sec for _, sec in by_key}):
        top = 0.0
        for scenario in SCENARIOS:
            if (scenario, sector) not in by_key:
                continue
            value = by_key[(scenario, sector)]
            if value < top:
                out[(scenario, sector)] = top
                raised.append(f"{sector}/{scenario} {value:.3f} → {top:.3f}")
            else:
                top = value
    if raised:
        warn(
            issues,
            f"La tabla shock no crecía con la severidad del escenario en {len(raised)} casos: "
            f"se subieron al máximo de los escenarios más suaves ({', '.join(raised)}).",
        )
    return out


def _probabilities(data_dir: Path, assumed: list[str], issues: list[str]) -> dict[str, float]:
    """Probabilidad base de cada escenario; las de demostración si la tabla no sirve."""
    name = "base_probabilities"
    table = valid_rows(
        read_table(data_dir, name, issues),
        name,
        [text("scenario", SCENARIOS), number("probability", ge=0.0, le=1.0)],
        issues,
    )
    if table is not None:
        table = unique_rows(table, ["scenario"], name, issues)
        probs = dict(zip(table["scenario"], table["probability"].astype(float), strict=True))
        if set(probs) == set(SCENARIOS) and sum(probs.values()) > 0:
            return {s: float(probs[s]) for s in SCENARIOS}
        warn(
            issues,
            f"La tabla {name} no tiene una probabilidad válida para cada escenario: se usan "
            "las de demostración.",
        )
    assumed.append("probabilidades base de los escenarios")
    return dict(demo.BASE_PROBABILITIES)


def _enfen_adjustment(
    data_dir: Path, assumed: list[str], issues: list[str]
) -> dict[str, dict[str, float]]:
    """Estado ENFEN → escenario → multiplicador (≥ 0); 1 si falta la fila."""
    table = valid_rows(
        read_table(data_dir, "enfen_adjustment", issues),
        "enfen_adjustment",
        [
            text("status", ENFEN_STATUSES),
            text("scenario", SCENARIOS),
            number("multiplier", ge=0.0),
        ],
        issues,
    )
    if table is None:
        assumed.append("ajuste de probabilidades por estado ENFEN")
        return {st: dict(v) for st, v in demo.ENFEN_ADJUSTMENT.items()}
    table = unique_rows(table, ["status", "scenario"], "enfen_adjustment", issues)
    out: dict[str, dict[str, float]] = {st: dict.fromkeys(SCENARIOS, 1.0) for st in ENFEN_STATUSES}
    for st, sc, m in zip(table["status"], table["scenario"], table["multiplier"], strict=True):
        out[str(st)][str(sc)] = float(m)
    return out


def _usable_adjustment(
    probabilities: dict[str, float], adjustment: dict[str, dict[str, float]], issues: list[str]
) -> dict[str, dict[str, float]]:
    """Sin multiplicadores en 1 para los estados cuyas probabilidades ajustadas suman 0.

    Si no, el motor rechazaría todos los cálculos con ese estado ENFEN.
    """
    out = {st: dict(v) for st, v in adjustment.items()}
    for st, multipliers in adjustment.items():
        if sum(probabilities[sc] * multipliers[sc] for sc in SCENARIOS) <= 0:
            warn(
                issues,
                f"El ajuste ENFEN del estado {st} deja todas las probabilidades en cero: se "
                "usa sin ajuste.",
            )
            out[st] = dict.fromkeys(SCENARIOS, 1.0)
    return out


def _exposure(
    data_dir: Path, zone_ids: list[str], assumed: list[str], issues: list[str]
) -> dict[str, float]:
    """Zona → exposición 0..1; el supuesto por defecto en las zonas sin dato válido."""
    table = valid_rows(
        read_table(data_dir, "zone_exposure", issues),
        "zone_exposure",
        [text("zone"), number("exposure", ge=0.0, le=1.0)],
        issues,
    )
    known: dict[str, float] = {}
    if table is not None:
        table = unique_rows(table, ["zone"], "zone_exposure", issues)
        known = dict(zip(table["zone"], table["exposure"].astype(float), strict=True))
    missing = [z for z in zone_ids if z not in known]
    if missing:
        assumed.append(f"exposición {DEFAULT_EXPOSURE} en {len(missing)} zonas sin capa de peligro")
    return {z: float(known.get(z, DEFAULT_EXPOSURE)) for z in zone_ids}


def _monthly_risk(
    data_dir: Path, exposure: dict[str, float], assumed: list[str], issues: list[str]
) -> dict[str, np.ndarray]:
    """Zona → 12 probabilidades de impacto (0..1); lluvias × exposición si falta."""
    name = "zone_monthly_risk"
    table = valid_rows(
        read_table(data_dir, name, issues),
        name,
        [text("zone"), month(), number("risk", ge=0.0, le=1.0)],
        issues,
    )
    known: dict[str, np.ndarray] = {}
    if table is not None:
        known = {
            z: np.asarray(r, dtype=float)
            for z, r in full_years(table, "zone", "risk", name, issues).items()
        }
    if any(z not in known for z in exposure):
        assumed.append("lluvias de noviembre a abril × exposición como riesgo mensual")
    return {z: known.get(z, demo.RAIN_PATTERN * e) for z, e in exposure.items()}


def _business_types(data_dir: Path, issues: list[str]) -> tuple[CatalogBusinessType, ...]:
    """Giros válidos del catálogo (id, nombre y sector no vacíos, sin ids repetidos)."""
    table = valid_rows(
        read_table(data_dir, "business_types", issues),
        "business_types",
        [text("id"), text("name"), text("bcrp_sector")],
        issues,
    )
    if table is None:
        return ()
    table = unique_rows(table, ["id"], "business_types", issues)
    return tuple(
        CatalogBusinessType(str(i), str(n), str(s))
        for i, n, s in zip(table["id"], table["name"], table["bcrp_sector"], strict=True)
    )


def _zones(data_dir: Path, issues: list[str]) -> pd.DataFrame | None:
    """Zonas válidas del catálogo (sin ids repetidos), sin la exposición (sale de otra tabla)."""
    table = valid_rows(
        read_table(data_dir, "zones", issues),
        "zones",
        [
            text("id"),
            text("name"),
            text("province"),
            text("region"),
            number("lon", ge=-180.0, le=180.0),
            number("lat", ge=-90.0, le=90.0),
            number("active_companies", ge=0.0, default=0.0),
        ],
        issues,
    )
    return None if table is None else unique_rows(table, ["id"], "zones", issues)


def load_data(data_dir: Path) -> LoadedData:
    """`DataContext` y catálogos desde los datos procesados, o los de demostración.

    Nunca falla por un archivo malo (regla 9): lo que no se puede usar se avisa en `notices`
    y, si el catálogo de giros y zonas no sirve, se usa entero el de demostración.
    """
    issues: list[str] = []
    try:
        types = _business_types(data_dir, issues)
        zones_table = _zones(data_dir, issues)
        if not types or zones_table is None or zones_table.empty:
            logger.info("Sin catálogo de giros y zonas en %s: se usa el de demostración", data_dir)
            return _demo_with(issues)
        return _real_data(data_dir, types, zones_table, issues)
    except (KeyError, ValueError, TypeError, AttributeError):
        # Última red: un formato que la validación no previó no tumba la API.
        logger.exception("No se pudieron armar los datos de %s: se usa la demostración", data_dir)
        return _demo_with([*issues, UNREADABLE_NOTICE])


def _demo_with(issues: list[str]) -> LoadedData:
    demo_loaded = demo_data()
    if not issues:
        return demo_loaded
    return replace(demo_loaded, notices=[*demo_loaded.notices, *_issue_notices(issues)])


def _issue_notices(issues: list[str]) -> list[str]:
    return [f"Datos con problemas al arrancar: {' '.join(issues)}"] if issues else []


def _real_data(
    data_dir: Path,
    types: tuple[CatalogBusinessType, ...],
    zones_table: pd.DataFrame,
    issues: list[str],
) -> LoadedData:
    assumed: list[str] = []
    zone_ids = [str(z) for z in zones_table["id"]]
    exposure = _exposure(data_dir, zone_ids, assumed, issues)
    zones = tuple(
        CatalogZone(
            id=str(r["id"]),
            name=str(r["name"]),
            province=str(r["province"]),
            region=str(r["region"]),
            lon=float(r["lon"]),
            lat=float(r["lat"]),
            active_companies=int(r["active_companies"]),
            exposure=exposure[str(r["id"])],
        )
        for r in zones_table.to_dict("records")
    )
    supplier_issues: list[str] = []
    probabilities = _probabilities(data_dir, assumed, issues)
    context = DataContext(
        seasonality=_seasonality(data_dir, types, assumed, issues),
        zone_exposure=exposure,
        supplier_business_type=_suppliers(data_dir, types, assumed, supplier_issues),
        shock=_shock(data_dir, types, assumed, issues),
        zone_monthly_risk=_monthly_risk(data_dir, exposure, assumed, issues),
        base_probabilities=probabilities,
        enfen_adjustment=_usable_adjustment(
            probabilities, _enfen_adjustment(data_dir, assumed, issues), issues
        ),
        income_volatility=_income_volatility(data_dir, types, issues),
    )
    notices = []
    if assumed:
        notices.append("Supuestos mientras falta la fuente: " + "; ".join(assumed) + ".")
    notices.extend(supplier_issues)
    notices.extend(_issue_notices(issues))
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
    table = read_table(data_dir, "supplier_business_types", issues)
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
