import math
from pathlib import Path

import pandas as pd
import pytest

from scripts.supplier_links import (
    ASSUMED,
    COLUMNS,
    build,
    colocation_index,
    load_links,
    supplier_exposure,
    validate_links,
)

DATA = Path(__file__).resolve().parents[2] / "data"
CATALOG = ("footwear", "leather", "bakery")


def _links(*pairs: tuple[str, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "business_type": g,
                "supplier_business_type": s,
                "rationale": "porque sí",
                "source": ASSUMED,
            }
            for g, s in pairs
        ]
    )


def _companies() -> pd.DataFrame:
    rows = [
        ("el_porvenir", "leather", 9),
        ("el_porvenir", "footwear", 60),
        ("el_porvenir", "bakery", 31),
        ("la_esperanza", "leather", 1),
        ("la_esperanza", "footwear", 40),
        ("la_esperanza", "bakery", 59),
    ]
    return pd.DataFrame(rows, columns=["zone", "business_type", "active_companies"])


def _exposure() -> pd.DataFrame:
    return pd.DataFrame({"zone": ["el_porvenir", "la_esperanza"], "exposure": [0.9, 0.4]})


def test_valid_table_has_no_problems():
    assert validate_links(_links(("footwear", "leather"), ("bakery", "bakery")), CATALOG) == []


@pytest.mark.parametrize(
    ("pairs", "expected"),
    [
        ((("pottery", "leather"),), "giro fuera del catálogo"),
        ((("footwear", "tannery"),), "proveedor fuera del catálogo"),
        ((("footwear", "leather"), ("footwear", "bakery")), "giro repetido"),
    ],
)
def test_invalid_rows_are_reported(pairs, expected):
    problems = validate_links(_links(*pairs), CATALOG)
    assert any(expected in p for p in problems)


def test_missing_columns_and_empty_rationale_are_reported():
    assert validate_links(pd.DataFrame({"business_type": ["footwear"]}), CATALOG) == [
        "faltan columnas: supplier_business_type, rationale, source"
    ]
    links = _links(("footwear", "leather"))
    links.loc[0, "rationale"] = " "
    links.loc[0, "source"] = None
    problems = validate_links(links, CATALOG)
    assert any("justificación" in p for p in problems)
    assert any("fuente" in p for p in problems)


def test_supplier_exposure_is_weighted_by_active_companies():
    out = supplier_exposure(
        _links(("footwear", "leather"), ("bakery", "bakery")), _companies(), _exposure()
    )
    footwear = out.set_index("business_type").loc["footwear"]
    assert footwear["supplier_companies"] == 10
    assert footwear["supplier_exposure"] == pytest.approx((9 * 0.9 + 1 * 0.4) / 10)
    bakery = out.set_index("business_type").loc["bakery"]
    assert bakery["supplier_exposure"] == pytest.approx((31 * 0.9 + 59 * 0.4) / 90)
    assert math.isnan(bakery["colocation_index"])  # su propio proveedor: no es evidencia


def test_supplier_without_companies_has_no_exposure():
    out = supplier_exposure(_links(("bakery", "leather")), _companies().iloc[2:3], _exposure())
    assert out.loc[0, "supplier_companies"] == 0
    assert math.isnan(out.loc[0, "supplier_exposure"])


def test_colocation_index_is_above_one_when_client_sits_with_supplier():
    by_zone = _companies().pivot_table(
        index="zone", columns="business_type", values="active_companies", aggfunc="sum"
    )
    # el cuero está en El Porvenir (9 de 10) y el calzado también (60 de 100); la panadería no.
    assert colocation_index(by_zone, "footwear", "leather") > 1
    assert colocation_index(by_zone, "bakery", "leather") < 1
    assert math.isnan(colocation_index(by_zone, "footwear", "pottery"))


def test_build_refuses_invalid_table(tmp_path):
    (tmp_path / "fallback").mkdir()
    _links(("pottery", "leather")).to_json(
        tmp_path / "fallback" / "supplier_business_types.json", orient="records"
    )
    pd.DataFrame({"id": list(CATALOG)}).to_json(
        tmp_path / "fallback" / "business_types.json", orient="records"
    )
    with pytest.raises(SystemExit, match="inválida"):
        build(tmp_path)


def test_real_table_only_links_business_types_of_the_catalog():
    links = load_links(DATA / "fallback" / "supplier_business_types.json")
    catalog = pd.read_json(DATA / "fallback" / "business_types.json")["id"].astype(str)
    assert list(links.columns) == list(COLUMNS)
    assert validate_links(links, catalog) == []
    assert set(links["business_type"]) == set(catalog)  # una fila por giro, sin huecos
    mapping = dict(zip(links["business_type"], links["supplier_business_type"], strict=True))
    assert mapping["footwear"] == "leather"
    assert all(s.startswith(ASSUMED) or len(s) > 20 for s in links["source"])
