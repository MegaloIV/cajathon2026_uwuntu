"""Actividad principal de cada zona y su temporada (decisión 3 de la entrevista del ciclo).

Lee las dos tablas de `scripts/zone_main_activity.py` con `read_table` (primero
`data/processed/`, después `data/fallback/`):
- zone_main_activity: zone, main_business_type, main_share, main_sector, top3 (JSON), hhi,
  identified_companies, reliable;
- zone_activity_seasonality: zone, month, factor. Una zona sin sus 12 factores queda con
  temporada plana; la amplitud se calcula de los factores que se cargan.

Si no hay tabla, devuelve un diccionario vacío: el motor sigue solo con la temporada del giro.
"""

import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.datasets.context import read_table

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


def _text(value: object) -> str | None:
    """Texto sin espacios; None si falta (None, NaN o vacío)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    text = str(value).strip()
    return text or None


def _number(value: object) -> float:
    """Número; 0 si falta o no es un número."""
    if not isinstance(value, int | float | np.integer | np.floating):
        return 0.0
    number = float(value)
    return 0.0 if math.isnan(number) else number


def _top3(value: object) -> tuple[tuple[str, float], ...]:
    """Las 3 principales desde el texto JSON (o una lista ya leída)."""
    raw = json.loads(value) if isinstance(value, str) else value
    if not isinstance(raw, list):
        return ()
    return tuple(
        (str(item["business_type"]), float(item["share"]))
        for item in raw
        if isinstance(item, Mapping)
    )


def _seasonality(data_dir: Path) -> dict[str, tuple[float, ...]]:
    """Los 12 factores de cada zona con temporada completa y positiva, a promedio 1."""
    table = read_table(data_dir, SEASONALITY_TABLE)
    if table is None:
        logger.warning("Falta %s: la temporada de las zonas queda plana", SEASONALITY_TABLE)
        return {}
    out: dict[str, tuple[float, ...]] = {}
    for zone, rows in table.groupby("zone"):
        factors = rows.sort_values("month")["factor"].to_numpy(dtype=float)
        if factors.size == 12 and np.all(factors > 0):
            out[str(zone)] = tuple(float(f) for f in factors / factors.mean())
        else:
            logger.warning("Temporada incompleta o no positiva para la zona %s: se ignora", zone)
    return out


def _row(record: Mapping[str, object], factors: tuple[float, ...]) -> ZoneActivity:
    return ZoneActivity(
        zone=str(record["zone"]),
        main_business_type=_text(record["main_business_type"]),
        main_share=_number(record["main_share"]),
        main_sector=_text(record.get("main_sector")),
        top3=_top3(record.get("top3")),
        hhi=_number(record["hhi"]),
        identified_companies=int(_number(record["identified_companies"])),
        reliable=bool(record["reliable"]),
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
        zone = str(record["zone"])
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
