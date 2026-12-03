"""ETL del padrón reducido RUC (SUNAT): empresas activas de La Libertad por distrito y giro.

Fuente: padrón reducido RUC de SUNAT, archivo diario público
(https://www.sunat.gob.pe/descargaPRR/mrc137_padron_reducido.html). Es un `.txt` de
1.6 GB dentro de un zip, separado por `|` y en latin-1. Se lee en streaming desde el zip,
sin descomprimirlo a disco.

Qué se cuenta (apartado 3 de la propuesta):
- Contribuyentes con estado ACTIVO y UBIGEO de La Libertad (13xxxx).
- Solo personas jurídicas (RUC 20): el padrón solo trae dirección para ellas. De los RUC
  10 (personas naturales con negocio) solo unos 150 de La Libertad traen UBIGEO, frente a
  12 millones sin dirección en todo el país; no representan a los microempresarios y se
  dejan fuera (el script registra cuántos son).
- El giro se estima por palabras del nombre (`BUSINESS_TYPES`, en orden: gana el primero
  que coincide). Lo que no coincide va a `other_business`.
- No se cuentan los RUC 20 que no son negocios: Estado, iglesias, sindicatos, clubes y
  asociaciones o comités cuyo nombre no dice un giro (unos 1500 en La Libertad).

Privacidad (regla 7 de AGENTS.md): el nombre se usa solo en memoria para clasificar.
Las salidas son conteos por distrito y giro; nunca guardan RUC ni razón social.

Salidas en data/processed/ (todas con `source` y `downloaded_on`):
- sunat_companies.parquet: `zone`, `ubigeo`, `business_type`, `active_companies`.
- business_types.parquet: `id`, `name`, `bcrp_sector`, `active_companies`.
- zones.parquet: `id`, `name`, `province`, `region`, `ubigeo`, `lon`, `lat`,
  `active_companies` (sin geometría: está en districts.parquet).
Copia versionable en data/fallback/business_types.json y data/fallback/zones.json.

Necesita data/processed/districts.parquet (scripts/districts.py).

Uso (desde backend/; con -m porque importa scripts.bcrp_sectors):
    uv run python -m scripts.sunat_registry  # usa el último padron_reducido_ruc_*.zip de data/raw/
"""

import argparse
import json
import logging
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.bcrp_sectors import SECTORS

logger = logging.getLogger("sunat_registry")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SOURCE = "SUNAT, padrón reducido RUC"

REGION_UBIGEO = "13"  # La Libertad
ACTIVE = "ACTIVO"
COMPANY_RUC_PREFIX = "20"  # personas jurídicas: las únicas con dirección en el padrón
N_FIELDS = 16  # 15 columnas y un `|` al final de cada línea
GENERIC_TYPE = "other_business"
LEATHER_AND_FOOTWEAR = ("footwear", "leather")  # el rubro "cuero y calzado" de la propuesta
SECTOR_IDS = frozenset(s.sector for s in SECTORS)


@dataclass(frozen=True)
class BusinessType:
    id: str
    name: str  # nombre visible, en español
    bcrp_sector: str  # sector de scripts/bcrp_sectors.SECTORS: de ahí sale su temporada
    keywords: tuple[str, ...]  # expresiones regulares sobre el nombre normalizado


def _w(*stems: str) -> tuple[str, ...]:
    """Raíces de palabra: 'CALZAD' coincide con CALZADO, CALZADOS, CALZADOS…"""
    return tuple(rf"\b{s}" for s in stems)


def _exact(*words: str) -> tuple[str, ...]:
    """Palabras completas: 'PAN' coincide con PAN, no con PANAMERICANA."""
    return tuple(rf"\b{w}\b" for w in words)


# El orden importa: gana el primer giro que coincide. Primero los rubros específicos
# (manufactura, agro, pesca), después los genéricos (comercio, servicios).
BUSINESS_TYPES: tuple[BusinessType, ...] = (
    BusinessType(
        "footwear",
        "Calzado",
        "footwear",
        _w("CALZADO", "ZAPATER", "ZAPATO", "SHOE", "BOTIN", "SANDALIA"),
    ),
    BusinessType(
        "leather",
        "Curtiembre, cuero e insumos de calzado",
        "footwear",
        _w("CURTI", "CUERO", "PIELES", "SUELA", "HORMA", "MARROQUIN", "TALABARTER"),
    ),
    BusinessType(
        "bakery",
        "Panadería y pastelería",
        "bakery",
        (
            *_w("PANADER", "PANIFIC", "PASTELER", "REPOSTER", "BIZCOCH", "BAKERY"),
            *_exact("PAN", "PANES"),
        ),
    ),
    BusinessType(
        "apparel",
        "Confecciones y textil",
        "apparel",
        _w("CONFECCION", "TEXTIL", "TEJID", "PRENDA", "BORDAD", "UNIFORME", "SASTRER", "HILAD"),
    ),
    BusinessType(
        "furniture",
        "Muebles y carpintería",
        "furniture",
        _w("MUEBLE", "CARPINTER", "MADERA", "MADERER", "ASERRAD", "EBANIST", "MELAMIN"),
    ),
    BusinessType(
        "printing",
        "Imprenta y artes gráficas",
        "printing",
        _w("IMPRENTA", "GRAFIC", "IMPRESION", "IMPRESOR", "EDITOR", "SERIGRAF", "TIPOGRAF"),
    ),
    BusinessType(
        "metalworking",
        "Metalmecánica y soldadura",
        "metalworking",
        _w(
            "METALMECANIC",
            "METALIC",
            "METALURG",
            "SOLDADUR",
            "TORNER",
            "FUNDICION",
            "CERRAJER",
            "MAESTRANZA",
            "ESTRUCTURAS METAL",
        ),
    ),
    BusinessType(
        "food_processing",
        "Molinos y alimentos procesados",
        "manufacturing",
        _w(
            "MOLINO",
            "MOLINER",
            "ARROCER",
            "PILADORA",
            "ALIMENT",
            "FOODS",
            "LACTEO",
            "EMBUTID",
            "BEBIDA",
            "CONSERVAS",
            "AZUCAR",
        ),
    ),
    BusinessType(
        "agroexport",
        "Agroexportadora",
        "agroexport",
        (
            *_w("AGROEXPORT", "AGROINDUSTRI"),
            r"(?=.*\bEXPORT)(?=.*\b(?:AGR|FRUT|FRUIT|FRESH|FARM|PALTA|ESPARRAG|ARANDAN))",
        ),
    ),
    BusinessType(
        "agriculture",
        "Agrícola",
        "agriculture",
        (
            *_w("AGRICOL", "AGRO", "AGRARI", "FUNDO", "CULTIVO", "HORTICOL", "FRUTICOL"),
            *_w("SEMILLA", "VIVERO", "FERTILIZ", "AGRICULT", "ESPARRAG", "PALTA", "ARANDAN"),
        ),
    ),
    BusinessType(
        "livestock",
        "Pecuario y avícola",
        "livestock",
        _w("AVICOL", "AVICULT", "GANADER", "PORCIN", "PECUARI", "GRANJA", "VETERINAR", "CUYES"),
    ),
    BusinessType(
        "fishing",
        "Pesca y acuicultura",
        "fishing",
        _w("PESQU", "PESCA", "PESCAD", "ACUICOL", "ACUICULT", "MARISCO", "LANGOSTIN"),
    ),
    BusinessType(
        "mining",
        "Minería",
        "manufacturing",  # sin serie de minería en bcrp_sectors: supuesto documentado
        (
            *_w("MINERA", "MINERO", "MINERAL", "MINERI", "MINING", "AURIFER", "METALES"),
            *_exact("MINAS", "GOLD", "ORO"),
        ),
    ),
    BusinessType(
        "hardware_store",
        "Ferretería y materiales de construcción",
        "retail",
        _w(
            "FERRETER",
            "FERRE(?!R|L|IRA|YR)",  # marcas (FERREMAX), no apellidos (FERRER)
            "MATERIALES DE CONSTRUCCION",
            "PINTURA",
            "VIDRIER",
            "SANITARI",
        ),
    ),
    BusinessType(
        "construction",
        "Construcción e inmobiliaria",
        "construction",
        _w(
            "CONSTRUC",
            "CONTRATIST",
            "EDIFICA",
            "INMOBILIARI",
            "OBRAS",
            "CONCRET",
            "LADRILL",
            "ARQUITECT",
            "INGENIER",
            "CONSORCIO",  # en el padrón casi siempre son consorcios de obra pública
            "SUPERVISOR",
            "EJECUTOR",
            "VIAL",
            "HIDRAULIC",
            "PROYECTO",
            "MAQUINARIA",
            "ELECTRIC",
        ),
    ),
    BusinessType(
        "transport",
        "Transporte y logística",
        "services",
        _w(
            "TRANSPORT",
            "LOGISTIC",
            "COURIER",
            "CARGO",
            "MUDANZA",
            "TAXI",
            "MOTOTAXI",
        ),
    ),
    BusinessType(
        "lodging_tourism",
        "Hospedaje y turismo",
        "tourism",
        (
            *_w("HOTEL", "HOSTAL", "HOSPEDAJ", "TURIS", "TOURS", "TRAVEL", "VIAJES", "RESORT"),
            *_exact("INN", "LODGE", "TOUR"),
        ),
    ),
    BusinessType(
        "restaurant",
        "Restaurante y comida",
        "services",
        (
            *_w("RESTAUR", "CEVICH", "POLLER", "CHIFA", "PIZZ", "CAFETER", "GASTRONOM"),
            *_w("COMIDA", "SANGUCH", "PARRILL", "BRASA", "CATERING", "FOOD", "CHICHARRON"),
            *_exact("CAFE", "GRILL", "BAR"),
        ),
    ),
    BusinessType(
        "health",
        "Salud y farmacia",
        "services",
        _w(
            "CLINIC",
            "FARMAC",
            "BOTICA",
            "SALUD",
            "MEDIC",
            "DENTAL",
            "ODONTOLOG",
            "OPTICA",
            "POLICLINIC",
            "LABORATORIO",
            "HOSPITAL",
            "PHARMA",
            "FARMA",
        ),
    ),
    BusinessType(
        "education",
        "Educación",
        "services",
        _w("COLEGIO", "EDUCA", "ACADEMIA", "ESCUELA", "UNIVERSIDAD", "INSTITUTO", "NIDO"),
    ),
    BusinessType(
        "automotive",
        "Vehículos, repuestos y talleres",
        "retail",
        _w(
            "AUTOMOTR",
            "AUTOMOTOR",
            "MOTORS",
            "REPUESTO",
            "AUTOPARTE",
            "LUBRIC",
            "LLANTA",
            "NEUMATIC",
            "MECANIC",
            "TALLER",
            "MOTOS",
            "AUTOS",
            "CAR\\b",
            "DIESEL",
            "PARTS",
        ),
    ),
    BusinessType(
        "professional_services",
        "Servicios profesionales y a empresas",
        "services",
        _w(
            "CONSULT",
            "ASESOR",
            "CONTABL",
            "CONTADOR",
            "ABOGAD",
            "JURIDIC",
            "LEGAL",
            "AUDITOR",
            "SOFTWARE",
            "TECNOLOG",
            "INFORMATIC",
            "SISTEMAS",
            "MARKETING",
            "PUBLICID",
            "DIGITAL",
            "SOLUTION",
            "SOLUCIONES",
            "TECH",
            "COMPUTER",
            "TELECOMUNICAC",
            "COMUNICACION",
            "RADIO",
            "SEGURIDAD",
            "SECURITY",
            "SAFETY",
            "VIGILANCIA",
            "LIMPIEZA",
            "MANTENIMIENTO",
            "FINANC",
            "CREDITO",
            "AHORRO",
            "GESTION",
        ),
    ),
    BusinessType(
        "personal_services",
        "Belleza, eventos y servicios personales",
        "services",
        (
            *_w("BELLEZA", "SALON", "PELUQUER", "BARBER", "ESTETIC", "EVENTO", "PRODUCCION"),
            *_w("FOTOGRAF", "GIMNASIO", "GYM", "SPORT", "DEPORT", "LAVANDER", "STUDIO"),
            *_exact("SPA"),
        ),
    ),
    BusinessType(
        "grocery",
        "Bodega, abarrotes y minimarket",
        "retail",
        _w("BODEGA", "ABARROT", "MINIMARKET", "MARKET", "SUPERMERCAD", "AUTOSERVICIO", "LICORER"),
    ),
    BusinessType(
        "general_trade",
        "Comercio en general",
        "retail",
        _w(
            "COMERCI",
            "DISTRIBU",
            "IMPORT",
            "EXPORT",
            "TRADING",
            "NEGOCIAC",
            "TIENDA",
            "STORE",
            "BAZAR",
            "LIBRER",
            "GRIFO",
            "COMBUSTIBLE",
            "PETRO",
            "ESTACION DE SERVICIO",
            "VENTAS",
            "REPRESENTACION",
            "SUMINISTRO",
            "PRODUCTOS",
            "TRADE",
            "GAS",
        ),
    ),
    BusinessType(
        "manufacturing_other",
        "Otras industrias",
        "manufacturing",
        _w("INDUSTRI", "FABRICA", "MANUFACTUR", "PLASTIC", "QUIMIC", "ENVASE", "CARTON"),
    ),
    BusinessType(
        GENERIC_TYPE,
        "Otros negocios (rubro no identificable por el nombre)",
        "services",
        (),
    ),
)

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (bt.id, re.compile("|".join(bt.keywords))) for bt in BUSINESS_TYPES if bt.keywords
)

# Contribuyentes con RUC 20 que no son negocios: Estado, iglesias, sindicatos, clubes. No se
# cuentan como empresas aunque su nombre tenga una palabra de algún giro.
_PUBLIC_OR_RELIGIOUS = re.compile(
    "|".join(
        _w(
            "MUNICIPALIDAD",
            "GOBIERNO REGIONAL",
            "MINISTERIO",
            "DIRECCION REGIONAL",
            "UNIDAD DE GESTION EDUCATIVA",
            "UGEL",
            "INSTITUCION EDUCATIVA",
            "PODER JUDICIAL",
            "PROGRAMA NACIONAL",
            "PROYECTO ESPECIAL",
            "NUCLEO EJECUTOR",
            "IGLESIA",
            "PARROQUIA",
            "ARZOBISPADO",
            "OBISPADO",
            "CONGREGACION",
            "SINDICATO",
            "BENEFICENCIA",
            "CLUB",
            "RONDA CAMPESINA",
            "VASO DE LECHE",
            "COMEDOR POPULAR",
        )
    )
)
# Asociaciones, clubes y comités: solo se excluyen si su nombre no dice un giro (una
# asociación de productores agrícolas sí cuenta como agrícola).
_NON_PROFIT = re.compile(
    "|".join(
        _w(
            "ASOCIACION",
            "COMITE",
            "JUNTA",
            "COMUNIDAD",
            "FUNDACION",
            "FEDERACION",
            "COLEGIO DE",
            "CENTRO POBLADO",
            "COMISION",
            "MISION",
            "PATRONATO",
            "CAMPESINA",
        )
    )
)


def normalize_name(name: str) -> str:
    """Mayúsculas, sin tildes ni signos: 'Panadería "El Sol" S.A.C.' → 'PANADERIA EL SOL S A C'."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", ascii_name.upper()).split())


def classify(name: str) -> str | None:
    """Giro estimado por palabras del nombre (id de BUSINESS_TYPES); None si no es negocio."""
    normalized = normalize_name(name)
    if _PUBLIC_OR_RELIGIOUS.search(normalized):
        return None
    for type_id, pattern in _PATTERNS:
        if pattern.search(normalized):
            return type_id
    if _NON_PROFIT.search(normalized):
        return None
    return GENERIC_TYPE


@dataclass(frozen=True)
class RegistryRow:
    """Lo que se usa de una línea del padrón. El nombre no sale de este módulo."""

    ruc_prefix: str
    name: str
    status: str
    ubigeo: str


def parse_line(line: str) -> RegistryRow | None:
    """Una línea del padrón; None si está incompleta.

    Algunos nombres traen `|`: las columnas fijas se cuentan desde el final.
    """
    fields = line.rstrip("\r\n").split("|")
    extra = len(fields) - N_FIELDS
    if extra < 0:
        return None
    return RegistryRow(
        ruc_prefix=fields[0][:2],
        name="|".join(fields[1 : 2 + extra]),
        status=fields[2 + extra].strip(),
        ubigeo=fields[4 + extra].strip(),
    )


def iter_region_rows(lines: Iterable[bytes], region: str = REGION_UBIGEO) -> Iterator[RegistryRow]:
    """Filas con UBIGEO de la región (bytes en latin-1, con encabezado)."""
    marker = f"|{region}".encode()
    for raw in lines:
        if marker not in raw:  # descarta rápido las 18 millones de líneas sin esa región
            continue
        row = parse_line(raw.decode("latin-1"))
        if row is not None and row.ubigeo.startswith(region) and len(row.ubigeo) == 6:
            yield row


def iter_zip_lines(path: Path) -> Iterator[bytes]:
    """Líneas del único .txt del zip, sin descomprimir a disco."""
    with zipfile.ZipFile(path) as zf:
        (member,) = [n for n in zf.namelist() if n.lower().endswith(".txt")]
        with zf.open(member) as raw:
            yield from raw


@dataclass(frozen=True)
class Tally:
    companies: Counter[tuple[str, str]]  # (ubigeo, business_type) → empresas activas
    active_by_prefix: Counter[str]  # activos de la región por tipo de RUC (10, 15, 20…)
    non_business: int  # RUC 20 activos que no son negocios (Estado, iglesias, asociaciones)


def tally(rows: Iterable[RegistryRow]) -> Tally:
    """Cuenta las empresas activas (RUC 20) por distrito y giro."""
    companies: Counter[tuple[str, str]] = Counter()
    by_prefix: Counter[str] = Counter()
    non_business = 0
    for row in rows:
        if row.status != ACTIVE:
            continue
        by_prefix[row.ruc_prefix] += 1
        if row.ruc_prefix != COMPANY_RUC_PREFIX:
            continue
        business_type = classify(row.name)
        if business_type is None:
            non_business += 1
        else:
            companies[(row.ubigeo, business_type)] += 1
    return Tally(companies, by_prefix, non_business)


def build_companies(
    counts: Counter[tuple[str, str]], districts: pd.DataFrame, source: str, downloaded_on: date
) -> pd.DataFrame:
    """Conteos por zona y giro. Falla si un UBIGEO no está en los distritos."""
    zone_by_ubigeo = dict(zip(districts["ubigeo"], districts["id"], strict=True))
    unknown = sorted({ubigeo for ubigeo, _ in counts} - zone_by_ubigeo.keys())
    if unknown:
        raise ValueError(f"UBIGEO del padrón sin distrito en districts.parquet: {unknown}")
    rows = [
        {
            "zone": zone_by_ubigeo[ubigeo],
            "ubigeo": ubigeo,
            "business_type": business_type,
            "active_companies": n,
        }
        for (ubigeo, business_type), n in counts.items()
    ]
    df = pd.DataFrame(rows, columns=["zone", "ubigeo", "business_type", "active_companies"])
    df["active_companies"] = df["active_companies"].astype("int64")
    return df.sort_values(["ubigeo", "business_type"], ignore_index=True).assign(
        source=source, downloaded_on=downloaded_on
    )


def totals_by(companies: pd.DataFrame, column: str) -> dict[str, int]:
    """Empresas activas sumadas por una columna (`zone` o `business_type`)."""
    totals: Counter[str] = Counter()
    for key, n in zip(companies[column], companies["active_companies"], strict=True):
        totals[str(key)] += int(n)
    return dict(totals)


def build_business_types(companies: pd.DataFrame, source: str, downloaded_on: date) -> pd.DataFrame:
    """Catálogo de giros con su sector BCRP y cuántas empresas activas tiene."""
    totals = totals_by(companies, "business_type")
    return pd.DataFrame(
        [
            {
                "id": bt.id,
                "name": bt.name,
                "bcrp_sector": bt.bcrp_sector,
                "active_companies": totals.get(bt.id, 0),
                "source": source,
                "downloaded_on": downloaded_on,
            }
            for bt in BUSINESS_TYPES
        ]
    )


def build_zones(
    districts: pd.DataFrame, companies: pd.DataFrame, source: str, downloaded_on: date
) -> pd.DataFrame:
    """Catálogo de zonas (todos los distritos) con su total de empresas activas."""
    totals = totals_by(companies, "zone")
    zones = pd.DataFrame(
        [
            {
                "id": d["id"],
                "name": d["name"],
                "province": d["province"],
                "region": d["region"],
                "ubigeo": d["ubigeo"],
                "lon": round(float(d["lon"]), 6),
                "lat": round(float(d["lat"]), 6),
                "active_companies": totals.get(d["id"], 0),
                "source": f"{source}; límites: {d['source']}",
                "downloaded_on": downloaded_on,
            }
            for d in districts.to_dict("records")
        ]
    )
    return zones.sort_values(by="ubigeo", ignore_index=True)


def type_share(companies: pd.DataFrame, zone: str, business_types: Iterable[str]) -> float:
    """Proporción de las empresas activas de una zona que son de esos giros."""
    wanted = set(business_types)
    total = selected = 0
    for z, bt, n in zip(
        companies["zone"], companies["business_type"], companies["active_companies"], strict=True
    ):
        if z == zone:
            total += int(n)
            selected += int(n) if bt in wanted else 0
    return selected / total if total else 0.0


def fallback_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Filas de un catálogo para el JSON de respaldo (fechas en ISO)."""
    out = df.copy()
    out["downloaded_on"] = out["downloaded_on"].map(lambda d: d.isoformat())
    return out.to_dict(orient="records")


def _write_json(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _latest_raw() -> Path:
    files = sorted((DATA_DIR / "raw").glob("padron_reducido_ruc_*.zip"))
    if not files:
        raise SystemExit("No hay padron_reducido_ruc_*.zip en data/raw/ (ver scripts/README.md)")
    return files[-1]


def _log_validation(companies: pd.DataFrame) -> None:
    """Propuesta, apartado 3: El Porvenir concentra el calzado formal más que el Cercado."""
    for zone in ("el_porvenir", "florencia_de_mora", "la_esperanza", "alto_trujillo", "trujillo"):
        total = totals_by(companies, "zone").get(zone, 0)
        share = type_share(companies, zone, LEATHER_AND_FOOTWEAR)
        logger.info("  %-18s %6d empresas, cuero y calzado %.1f %%", zone, total, 100 * share)


def main() -> None:
    parser = argparse.ArgumentParser(description="Padrón SUNAT → empresas por distrito y giro")
    parser.add_argument("--zip", type=Path, default=None, help="padrón (por defecto, el último)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    zip_path: Path = args.zip or _latest_raw()
    downloaded_on = date.fromisoformat(zip_path.stem.removeprefix("padron_reducido_ruc_"))
    source = f"{SOURCE} ({downloaded_on.strftime('%d/%m/%Y')})"
    districts = pd.read_parquet(
        DATA_DIR / "processed" / "districts.parquet",
        columns=["ubigeo", "id", "name", "province", "region", "lon", "lat", "source"],
    )

    logger.info("Leyendo %s (streaming)…", zip_path.name)
    result = tally(iter_region_rows(iter_zip_lines(zip_path)))
    logger.info(
        "Activos de La Libertad con UBIGEO por tipo de RUC: %s", dict(result.active_by_prefix)
    )
    logger.info("RUC 20 activos que no son negocios (excluidos): %d", result.non_business)

    companies = build_companies(result.companies, districts, source, downloaded_on)
    business_types = build_business_types(companies, source, downloaded_on)
    zones = build_zones(districts, companies, source, downloaded_on)

    out = DATA_DIR / "processed"
    companies.to_parquet(out / "sunat_companies.parquet", index=False)
    business_types.to_parquet(out / "business_types.parquet", index=False)
    zones.to_parquet(out / "zones.parquet", index=False)

    fallback = DATA_DIR / "fallback"
    fallback.mkdir(exist_ok=True)
    _write_json(fallback / "business_types.json", fallback_records(business_types))
    _write_json(fallback / "zones.json", fallback_records(zones))

    by_type = totals_by(companies, "business_type")
    total = sum(by_type.values())
    generic = by_type.get(GENERIC_TYPE, 0)
    logger.info(
        "%d empresas activas (RUC 20) en %d zonas; sin giro: %d (%.1f %%)",
        total,
        companies["zone"].nunique(),
        generic,
        100 * generic / total,
    )
    ranking = business_types.sort_values("active_companies", ascending=False)
    for bt in ranking.to_dict("records"):
        logger.info("  %-22s %-14s %6d", bt["id"], bt["bcrp_sector"], bt["active_companies"])
    _log_validation(companies)


if __name__ == "__main__":
    main()
