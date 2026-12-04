"""Actividad principal de cada zona y su temporada (decisión 3 de la entrevista del ciclo).

Lee las dos tablas de `scripts/zone_main_activity.py` con `read_table` (primero
`data/processed/`, después `data/fallback/`):
- zone_main_activity: zone, main_business_type, main_share, main_sector, top3 (JSON), hhi,
  identified_companies, reliable;
- zone_activity_seasonality: zone, month, factor. Una zona sin sus 12 factores queda con
  temporada plana; la amplitud se calcula de los factores que se cargan.

Si no hay tabla, devuelve un diccionario vacío: el motor sigue solo con la temporada del giro.
Una fila con participaciones fuera de 0..1, cantidades negativas o números infinitos se
descarta (y se registra en el log); `reliable` solo es verdadero si lo dice claramente.
"""

import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np

from app.datasets.context import read_table
from app.datasets.validation import (
    as_float,
    as_text,
    full_years,
    month,
    normalized_factors,
    number,
    text,
    valid_rows,
)
from app.domain.contract import ZoneSeason

logger = logging.getLogger(__name__)

SUMMARY_TABLE = "zone_main_activity"
SEASONALITY_TABLE = "zone_activity_seasonality"
REQUIRED = ("zone", "main_business_type", "main_share", "hhi", "identified_companies", "reliable")
FLAT = (1.0,) * 12


@dataclass(frozen=True)
class ZoneActivity:
    """Mezcla de giros de una zona según el padrón SUNAT (sin `other_business`)."""

    zone: str
    main_business_type: str | None  # None si la zona no tiene empresas con giro identificado
    main_share: float  # 0..1; 0 sin empresas identificadas
    main_sector: str | None
    top3: tuple[tuple[str, float], ...]  # (giro, participación), de mayor a menor
    hhi: float  # Σ participación², 0..1; 0 sin empresas identificadas
    identified_companies: int
    reliable: bool  # False con pocas empresas: la mezcla no es representativa
    seasonality: tuple[float, ...]  # 12 factores (enero..diciembre), promedio 1
    seasonal_amplitude: float  # máx − mín de `seasonality`


def _number(value: object) -> float:
    """Número finito; 0 si falta (None o NaN). `ValueError` si no es un número o es infinito."""
    if value is None or isinstance(value, bool):
        return 0.0 if value is None else _invalid(value)
    number = as_float(value)
    if math.isnan(number) and as_text(value) is None:
        return 0.0
    if not math.isfinite(number):
        return _invalid(value)
    return number


def _invalid(value: object) -> float:
    raise ValueError(f"No es un número válido: {value!r}")


def _fraction(value: object) -> float:
    """Participación de 0 a 1 (0 si falta); `ValueError` fuera de rango."""
    number = _number(value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"Participación fuera de 0..1: {number}")
    return number


def _count(value: object) -> int:
    """Cantidad de empresas, entera y no negativa (0 si falta)."""
    number = _number(value)
    if number < 0:
        raise ValueError(f"Cantidad negativa de empresas: {number}")
    return int(number)


def _flag(value: object) -> bool:
    """Booleano estricto: `"false"` o `"no"` no cuentan como verdadero."""
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, int | float | np.integer | np.floating):
        return value == 1
    return isinstance(value, str) and value.strip().lower() in {"true", "1", "sí", "si", "yes"}


def _top3(value: object) -> tuple[tuple[str, float], ...]:
    """Las 3 principales desde el texto JSON (o una lista ya leída); vacío si no se entiende."""
    try:
        raw = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        logger.warning("top3 no es un JSON válido: se deja vacío")
        return ()
    if not isinstance(raw, list | tuple | np.ndarray):
        return ()
    out: list[tuple[str, float]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        business_type = as_text(item.get("business_type"))
        share = as_float(item.get("share"))
        if business_type is not None and 0.0 <= share <= 1.0:
            out.append((business_type, share))
    return tuple(out[:3])


def _seasonality(data_dir: Path) -> dict[str, tuple[float, ...]]:
    """Los 12 factores de cada zona con temporada completa y positiva, a promedio 1."""
    issues: list[str] = []
    table = valid_rows(
        read_table(data_dir, SEASONALITY_TABLE, issues),
        SEASONALITY_TABLE,
        [text("zone"), month(), number("factor", gt=0)],
        issues,
    )
    if table is None:
        logger.warning("Falta %s: la temporada de las zonas queda plana", SEASONALITY_TABLE)
        return {}
    out: dict[str, tuple[float, ...]] = {}
    series = full_years(
        table,
        "zone",
        "factor",
        SEASONALITY_TABLE,
        issues,
        accept=lambda f: normalized_factors(f) is not None,
    )
    for zone, factors in series.items():
        out[zone] = tuple(float(f) for f in cast(np.ndarray, normalized_factors(factors)))
    return out


def _row(record: Mapping[str, object], factors: tuple[float, ...]) -> ZoneActivity:
    zone = as_text(record["zone"])
    if zone is None:
        raise ValueError("Fila sin zona")
    return ZoneActivity(
        zone=zone,
        main_business_type=as_text(record["main_business_type"]),
        main_share=_fraction(record["main_share"]),
        main_sector=as_text(record.get("main_sector")),
        top3=_top3(record.get("top3")),
        hhi=_fraction(record["hhi"]),
        identified_companies=_count(record["identified_companies"]),
        reliable=_flag(record["reliable"]),
        seasonality=factors,
        seasonal_amplitude=max(factors) - min(factors),
    )


def load_zone_activity(data_dir: Path) -> dict[str, ZoneActivity]:
    """Zona → su actividad principal y su temporada; vacío si no hay tabla."""
    table = read_table(data_dir, SUMMARY_TABLE)
    if table is None:
        logger.warning("Falta %s: el perfil no usa la actividad de la zona", SUMMARY_TABLE)
        return {}
    missing = [c for c in REQUIRED if c not in table.columns]
    if missing:
        logger.warning("%s sin columnas %s: no se usa", SUMMARY_TABLE, ", ".join(missing))
        return {}
    by_zone = _seasonality(data_dir)
    out: dict[str, ZoneActivity] = {}
    for record in table.to_dict("records"):
        zone = str(as_text(record["zone"]))
        if zone in out:
            logger.warning("Zona repetida en %s: %s; se usa la primera", SUMMARY_TABLE, zone)
            continue
        try:
            out[zone] = _row({str(k): v for k, v in record.items()}, by_zone.get(zone, FLAT))
        except (ValueError, TypeError, KeyError):
            logger.warning(
                "Fila inválida de %s para la zona %s", SUMMARY_TABLE, zone, exc_info=True
            )
    flat = sum(1 for zone in out if zone not in by_zone)
    if flat:
        logger.warning("%d zonas sin temporada propia: quedan planas", flat)
    logger.info(
        "Actividad de las zonas: %d zonas, %d confiables",
        len(out),
        sum(a.reliable for a in out.values()),
    )
    return out


def zone_seasons(activity: dict[str, ZoneActivity]) -> dict[str, ZoneSeason]:
    """Zona → temporada de su actividad principal, en el formato que lee el motor."""
    return {
        zone: ZoneSeason(
            seasonality=np.array(a.seasonality, dtype=float),
            main_sector=a.main_sector,
            hhi=a.hhi,
            reliable=a.reliable,
        )
        for zone, a in activity.items()
    }
