import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from scripts.bcrp_sectors import SECTORS
from scripts.sunat_registry import (
    BUSINESS_TYPES,
    GENERIC_TYPE,
    LEATHER_AND_FOOTWEAR,
    build_business_types,
    build_companies,
    build_zones,
    classify,
    fallback_records,
    iter_region_rows,
    normalize_name,
    parse_line,
    tally,
    type_share,
)

FALLBACK = Path(__file__).resolve().parents[2] / "data" / "fallback"
ID = re.compile(r"^[a-z0-9_]+$")
DAY = date(2026, 12, 3)
EMPTY = "|-" * 10 + "|"  # las 10 columnas de dirección vacías y el `|` final


def _line(ruc: str, name: str, status: str = "ACTIVO", ubigeo: str = "130102") -> bytes:
    return f"{ruc}|{name}|{status}|HABIDO|{ubigeo}{EMPTY}\n".encode("latin-1")


DISTRICTS = pd.DataFrame(
    {
        "ubigeo": ["130101", "130102", "130103"],
        "id": ["trujillo", "el_porvenir", "florencia_de_mora"],
        "name": ["Trujillo", "El Porvenir", "Florencia de Mora"],
        "province": ["Trujillo"] * 3,
        "region": ["La Libertad"] * 3,
        "lon": [-79.02, -78.98, -79.02],
        "lat": [-8.11, -8.05, -8.08],
        "source": ["HDX"] * 3,
    }
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("CALZADOS LOS ANDES S.A.C.", "footwear"),
        ("FABRICA DE ZAPATOS EL PORVENIR E.I.R.L.", "footwear"),
        ("CURTIEMBRE DEL NORTE S.A.C.", "leather"),
        ("SUELAS Y HORMAS TRUJILLO S.R.L.", "leather"),
        ("Panadería y Pastelería 'El Sol' S.A.C.", "bakery"),
        ("EL PAN DE CADA DIA S.A.C.", "bakery"),
        ("FERRETERIA EL MAESTRO S.A.C.", "hardware_store"),
        ("DISTRIBUIDORA DE MATERIALES DE CONSTRUCCION S.A.C.", "hardware_store"),
        ("CONSTRUCTORA E INMOBILIARIA LOS PINOS S.A.C.", "construction"),
        ("CONSORCIO VIAL CHICAMA", "construction"),
        ("EMPRESA DE TRANSPORTES Y TURISMO NORTE S.A.", "transport"),
        ("HOTEL LIBERTADOR S.A.", "lodging_tourism"),
        ("AGROEXPORTADORA DEL VALLE S.A.C.", "agroexport"),
        ("EXPORTADORA DE FRUTAS FRESCAS S.A.C.", "agroexport"),
        ("AGRICOLA SAN JOSE S.A.", "agriculture"),
        ("AVICOLA LA GRANJA S.A.C.", "livestock"),
        ("PESQUERA SALAVERRY S.A.C.", "fishing"),
        ("CONFECCIONES TEXTILES MODA S.A.C.", "apparel"),
        ("MUEBLERIA Y CARPINTERIA SANTA ROSA E.I.R.L.", "furniture"),
        ("IMPRENTA GRAFICA DEL NORTE S.A.C.", "printing"),
        ("ESTRUCTURAS METALICAS Y SOLDADURA S.A.C.", "metalworking"),
        ("MOLINO EL CORAZON S.A.C.", "food_processing"),
        ("MINERA AURIFERA PATAZ S.A.", "mining"),
        ("CEVICHERIA EL MUELLE E.I.R.L.", "restaurant"),
        ("BOTICA SAN MARTIN S.A.C.", "health"),
        ("COLEGIO PARTICULAR SAN JUAN S.A.C.", "education"),
        ("REPUESTOS Y LUBRICANTES DEL NORTE S.A.C.", "automotive"),
        ("ESTUDIO JURIDICO ASESORES S.A.C.", "professional_services"),
        ("SALON DE BELLEZA Y SPA LUNA E.I.R.L.", "personal_services"),
        ("MINIMARKET LA ECONOMICA E.I.R.L.", "grocery"),
        ("COMERCIALIZADORA DEL NORTE S.A.C.", "general_trade"),
        ("INDUSTRIAS PLASTICAS TRUJILLO S.A.C.", "manufacturing_other"),
        ("INVERSIONES GENERALES MAMANI S.A.C.", GENERIC_TYPE),
        ("ASOCIACION DE PRODUCTORES AGRICOLAS DEL VALLE", "agriculture"),
    ],
)
def test_classifies_business_type_by_name_keywords(name, expected):
    assert classify(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "PANAMERICANA DE SERVICIOS S.A.C.",  # PAN solo como palabra completa
        "ZAPATA Y HERMANOS S.A.C.",  # apellido, no zapatería
        "FERRER INVERSIONES S.A.C.",  # apellido, no ferretería
        "MINERVA CORPORACION S.A.C.",  # no es minera
        "CALZADA DEL SOL S.A.C.",  # calzada (vía), no calzado
    ],
)
def test_keywords_do_not_match_lookalike_words(name):
    assert classify(name) == GENERIC_TYPE


@pytest.mark.parametrize(
    "name",
    [
        "MUNICIPALIDAD DISTRITAL DE EL PORVENIR",
        "IGLESIA EVANGELICA PENTECOSTAL",
        "ASOCIACION DE VIVIENDA LOS JARDINES",
        "CLUB DEPORTIVO SANTA ROSA",  # el giro deportivo no salva a un club
        "INSTITUCION EDUCATIVA N 80001",
    ],
)
def test_public_and_non_profit_entities_are_not_businesses(name):
    assert classify(name) is None


def test_normalize_name_drops_accents_and_signs():
    assert normalize_name('Panadería "Ñuño" S.A.C.') == "PANADERIA NUNO S A C"


def test_business_type_ids_are_unique_and_valid():
    ids = [bt.id for bt in BUSINESS_TYPES]
    assert len(ids) == len(set(ids))
    assert all(ID.match(i) for i in ids)
    assert ids[-1] == GENERIC_TYPE  # el genérico va al final: no tapa a ningún giro


def test_every_business_type_has_a_known_bcrp_sector():
    sectors = {s.sector for s in SECTORS}
    assert all(bt.bcrp_sector in sectors for bt in BUSINESS_TYPES)


def test_leather_and_footwear_use_the_footwear_sector():
    by_id = {bt.id: bt for bt in BUSINESS_TYPES}
    assert {by_id[i].bcrp_sector for i in LEATHER_AND_FOOTWEAR} == {"footwear"}


def test_parse_line_reads_fixed_columns():
    row = parse_line(_line("20123456789", "CALZADOS X S.A.C.").decode("latin-1"))
    assert row is not None
    assert (row.ruc_prefix, row.status, row.ubigeo) == ("20", "ACTIVO", "130102")


def test_parse_line_with_pipe_in_name_counts_columns_from_the_end():
    row = parse_line(_line("20123456789", "A|B S.A.C.", ubigeo="130101").decode("latin-1"))
    assert row is not None
    assert (row.name, row.status, row.ubigeo) == ("A|B S.A.C.", "ACTIVO", "130101")


def test_parse_line_rejects_truncated_lines():
    assert parse_line("20123456789|X|ACTIVO") is None


def test_only_active_companies_of_the_region_are_counted():
    lines = [
        b"RUC|NOMBRE O RAZ\xd3N SOCIAL|ESTADO DEL CONTRIBUYENTE|...\n",
        _line("20000000001", "CALZADOS A S.A.C."),
        _line("20000000002", "CALZADOS B S.A.C."),
        _line("20000000003", "CALZADOS C S.A.C.", status="BAJA DE OFICIO"),
        _line("20000000004", "CALZADOS D S.A.C.", ubigeo="140101"),  # otra región
        _line("10000000005", "PEREZ GOMEZ JUAN", ubigeo="130101"),  # persona natural
        _line("10000000006", "PEREZ GOMEZ ANA", ubigeo="-"),
        _line("20000000007", "MUNICIPALIDAD DISTRITAL DE EL PORVENIR"),
        _line("20000000008", "INVERSIONES X S.A.C.", ubigeo="130101"),
    ]
    result = tally(iter_region_rows(lines))
    assert result.companies == Counter({("130102", "footwear"): 2, ("130101", GENERIC_TYPE): 1})
    assert result.active_by_prefix == Counter({"20": 4, "10": 1})
    assert result.non_business == 1


def _companies() -> pd.DataFrame:
    counts = Counter(
        {
            ("130102", "footwear"): 6,
            ("130102", "leather"): 2,
            ("130102", GENERIC_TYPE): 92,
            ("130101", "footwear"): 1,
            ("130101", GENERIC_TYPE): 999,
        }
    )
    return build_companies(counts, DISTRICTS, "SUNAT", DAY)


def test_aggregate_has_no_ruc_or_names():
    companies = _companies()
    assert list(companies.columns) == [
        "zone",
        "ubigeo",
        "business_type",
        "active_companies",
        "source",
        "downloaded_on",
    ]
    assert not any("ruc" in c or "name" in c for c in companies.columns)


def test_unknown_ubigeo_fails():
    with pytest.raises(ValueError, match="139999"):
        build_companies(Counter({("139999", "footwear"): 1}), DISTRICTS, "SUNAT", DAY)


def test_every_district_is_a_zone_even_without_companies():
    zones = build_zones(DISTRICTS, _companies(), "SUNAT", DAY)
    assert list(zones["id"]) == ["trujillo", "el_porvenir", "florencia_de_mora"]
    assert dict(zip(zones["id"], zones["active_companies"], strict=True)) == {
        "trujillo": 1000,
        "el_porvenir": 100,
        "florencia_de_mora": 0,
    }
    assert {"source", "downloaded_on"} <= set(zones.columns)


def test_business_types_catalog_lists_every_type_with_its_total():
    catalog = build_business_types(_companies(), "SUNAT", DAY)
    assert list(catalog["id"]) == [bt.id for bt in BUSINESS_TYPES]
    totals = dict(zip(catalog["id"], catalog["active_companies"], strict=True))
    assert (totals["footwear"], totals["leather"], totals["bakery"]) == (7, 2, 0)


def test_type_share_by_zone():
    companies = _companies()
    assert type_share(companies, "el_porvenir", LEATHER_AND_FOOTWEAR) == pytest.approx(0.08)
    assert type_share(companies, "trujillo", LEATHER_AND_FOOTWEAR) == pytest.approx(0.001)
    assert type_share(companies, "florencia_de_mora", LEATHER_AND_FOOTWEAR) == 0.0


def test_fallback_records_are_json_serializable():
    records = fallback_records(build_business_types(_companies(), "SUNAT", DAY))
    assert json.loads(json.dumps(records))[0]["downloaded_on"] == "2026-12-03"


# Copias versionadas en data/fallback/ (las genera scripts/sunat_registry.py).


def _fallback(name: str) -> list[dict]:
    path = FALLBACK / name
    if not path.exists():
        pytest.skip(f"sin {path.name}: correr scripts/sunat_registry.py")
    return json.loads(path.read_text(encoding="utf-8"))


def test_fallback_zones_are_the_la_libertad_districts():
    zones = _fallback("zones.json")
    ids = [z["id"] for z in zones]
    assert len(ids) == len(set(ids)) == 84
    assert all(ID.match(i) for i in ids)
    assert all(z["ubigeo"].startswith("13") and len(z["ubigeo"]) == 6 for z in zones)
    assert {"trujillo", "el_porvenir", "alto_trujillo", "florencia_de_mora"} <= set(ids)
    assert all("geometry" not in z for z in zones)


def test_fallback_business_types_have_known_sectors():
    types = _fallback("business_types.json")
    sectors = {s.sector for s in SECTORS}
    assert [t["id"] for t in types] == [bt.id for bt in BUSINESS_TYPES]
    assert all(t["bcrp_sector"] in sectors for t in types)
