import json

import pandas as pd
import pytest

from scripts.districts import (
    OSM_DISTRICTS,
    OsmDistrict,
    accented,
    build_metadata,
    check_osm_feature,
    validate_metadata,
    zone_id,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Trujillo", "trujillo"),
        ("El Porvenir", "el_porvenir"),
        ("Florencia de Mora", "florencia_de_mora"),
        ("Víctor Larco Herrera", "victor_larco_herrera"),
        ("Rázuri", "razuri"),
    ],
)
def test_zone_id_is_ascii_snake_case(name, expected):
    assert zone_id(name) == expected


def test_accents_are_added_only_where_known():
    assert accented("Victor Larco Herrera") == "Víctor Larco Herrera"
    assert accented("Sanchez Carrion") == "Sánchez Carrión"
    assert accented("El Porvenir") == "El Porvenir"


def _hdx() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ubigeo": ["130102", "130101", "130111"],
            "name": ["El Porvenir", "Trujillo", "Victor Larco Herrera"],
            "province": ["Trujillo"] * 3,
        }
    )


def test_metadata_adds_districts_created_after_hdx():
    meta = build_metadata(_hdx())
    assert list(meta["ubigeo"]) == ["130101", "130102", "130111", "130112"]
    assert list(meta["id"]) == ["trujillo", "el_porvenir", "victor_larco_herrera", "alto_trujillo"]
    assert set(meta["region"]) == {"La Libertad"}
    assert meta.loc[meta["ubigeo"] == "130111", "name"].item() == "Víctor Larco Herrera"


def test_metadata_rejects_repeated_ids():
    meta = build_metadata(_hdx())
    repeated = pd.concat([meta, meta.iloc[[0]].assign(ubigeo="130199")], ignore_index=True)
    with pytest.raises(ValueError, match="ids repetidos"):
        validate_metadata(repeated)


def test_metadata_rejects_other_regions():
    meta = build_metadata(_hdx())
    with pytest.raises(ValueError, match="fuera de La Libertad"):
        validate_metadata(meta.assign(ubigeo=["140101", "130102", "130111", "130112"]))


def _feature(ubigeo: str) -> dict:
    return {
        "properties": {"extratags": {"pe:ubigeo": ubigeo}},
        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
    }


def test_osm_polygon_must_carry_the_expected_ubigeo():
    district = OSM_DISTRICTS[0]
    assert json.loads(check_osm_feature(_feature(district.ubigeo), district))["type"] == "Polygon"
    with pytest.raises(ValueError, match="pe:ubigeo"):
        check_osm_feature(_feature("130102"), OsmDistrict("130112", 1, "Alto Trujillo", "Trujillo"))
