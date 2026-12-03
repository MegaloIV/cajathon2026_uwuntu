import pandas as pd
import pytest

from scripts.zone_monthly_risk import (
    MONTHS,
    monthly_risk,
    nearest_cells,
    parse_power_climatology,
    rain_profiles,
    validate_risk,
)

RAINY = [2.0, 3.0, 4.0, 2.0, 0.5, 0.0, 0.0, 0.0, 0.0, 0.2, 0.5, 1.0]


def _feature(lon: float, lat: float, values: list[float]) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat, 0.0]},
        "properties": {
            "parameter": {"PRECTOTCORR": dict(zip(MONTHS, values, strict=True)) | {"ANN": 1.0}}
        },
    }


def _payload(*features: dict) -> dict:
    return {"type": "FeatureCollection", "header": {"fill_value": -999.0}, "features": features}


def _by_month(table: pd.DataFrame, column: str, zone: str | None = None) -> dict[int, float]:
    zones = table["zone"] if zone is not None else [None] * len(table)
    return {
        int(m): float(v)
        for z, m, v in zip(zones, table["month"], table[column], strict=True)
        if z == zone
    }


def test_power_climatology_is_parsed_into_twelve_months_per_cell():
    table = parse_power_climatology(
        _payload(_feature(-79.0, -8.0, RAINY), _feature(-78.375, -8.0, [1.0] * 12))
    )
    assert len(table) == 24
    march = table[(table["lon"] == -79.0) & (table["month"] == 3)]
    assert march["rain"].item() == 4.0


def test_missing_values_are_rejected():
    with pytest.raises(ValueError, match="sin dato"):
        parse_power_climatology(_payload(_feature(-79.0, -8.0, [-999.0, *RAINY[1:]])))


def test_profile_is_scaled_to_the_rainiest_month():
    profiles = rain_profiles(parse_power_climatology(_payload(_feature(-79.0, -8.0, RAINY))))
    profile = _by_month(profiles, "rain_profile")
    assert max(profile.values()) == 1.0
    assert profile[3] == 1.0
    assert profile[1] == 0.5


def test_dry_cell_has_a_flat_zero_profile():
    profiles = rain_profiles(parse_power_climatology(_payload(_feature(-79.0, -8.0, [0.0] * 12))))
    assert set(_by_month(profiles, "rain_profile").values()) == {0.0}


def _two_cells() -> pd.DataFrame:
    return rain_profiles(
        parse_power_climatology(
            _payload(_feature(-79.0, -8.0, RAINY), _feature(-78.375, -8.0, [1.0] * 12))
        )
    )


def test_each_zone_takes_its_nearest_cell():
    zones = pd.DataFrame({"zone": ["coast", "sierra"], "lon": [-79.1, -78.3], "lat": [-8.1, -7.9]})
    cells = nearest_cells(zones, _two_cells()).set_index("zone")
    assert cells.loc["coast", "lon"] == -79.0
    assert cells.loc["sierra", "lon"] == -78.375


def test_zones_far_from_the_grid_are_rejected():
    zones = pd.DataFrame({"zone": ["lima"], "lon": [-77.0], "lat": [-12.0]})
    with pytest.raises(ValueError, match="fuera de la grilla"):
        nearest_cells(zones, _two_cells())


def test_risk_is_exposure_times_profile_for_twelve_months_per_zone():
    profiles = _two_cells()
    zones = pd.DataFrame({"zone": ["coast", "sierra"], "lon": [-79.1, -78.3], "lat": [-8.1, -7.9]})
    exposure = pd.DataFrame({"zone": ["coast", "sierra"], "exposure": [0.8, 0.5]})
    table = monthly_risk(exposure, nearest_cells(zones, profiles), profiles)
    validate_risk(table, {"coast", "sierra"})
    coast = _by_month(table, "risk", "coast")
    assert coast[3] == pytest.approx(0.8)
    assert coast[1] == pytest.approx(0.4)
    assert coast[7] == 0.0
    assert set(_by_month(table, "risk", "sierra").values()) == {0.5}


def test_validation_rejects_missing_months_and_zones():
    profiles = _two_cells()
    zones = pd.DataFrame({"zone": ["coast"], "lon": [-79.1], "lat": [-8.1]})
    exposure = pd.DataFrame({"zone": ["coast"], "exposure": [0.8]})
    table = monthly_risk(exposure, nearest_cells(zones, profiles), profiles)
    with pytest.raises(ValueError, match="12 meses"):
        validate_risk(table.iloc[:11], {"coast"})
    with pytest.raises(ValueError, match="12 meses"):
        validate_risk(table, {"coast", "sierra"})
