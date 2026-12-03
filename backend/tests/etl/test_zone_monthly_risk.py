from datetime import date

import pandas as pd
import pytest

from scripts.zone_monthly_risk import (
    ARID_ANNUAL_MM,
    CHIRPS_CLIMATOLOGY,
    MONTHS,
    SOURCE_CHIRPS,
    SOURCE_POWER,
    chirps_zone_profiles,
    monthly_risk,
    nearest_cells,
    parse_power_climatology,
    power_zone_profiles,
    rain_profiles,
    validate_risk,
    zone_profiles,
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


ZONES = pd.DataFrame({"zone": ["coast", "sierra"], "lon": [-79.1, -78.3], "lat": [-8.1, -7.9]})
TWO_CELLS = _payload(_feature(-79.0, -8.0, RAINY), _feature(-78.375, -8.0, [1.0] * 12))


def test_risk_is_exposure_times_profile_for_twelve_months_per_zone():
    exposure = pd.DataFrame({"zone": ["coast", "sierra"], "exposure": [0.8, 0.5]})
    table = monthly_risk(exposure, power_zone_profiles(ZONES, TWO_CELLS))
    validate_risk(table, {"coast", "sierra"})
    coast = _by_month(table, "risk", "coast")
    assert coast[3] == pytest.approx(0.8)
    assert coast[1] == pytest.approx(0.4)
    assert coast[7] == 0.0
    assert set(_by_month(table, "risk", "sierra").values()) == {0.5}


def test_validation_rejects_missing_months_and_zones():
    zones = pd.DataFrame({"zone": ["coast"], "lon": [-79.1], "lat": [-8.1]})
    exposure = pd.DataFrame({"zone": ["coast"], "exposure": [0.8]})
    table = monthly_risk(exposure, power_zone_profiles(zones, TWO_CELLS))
    with pytest.raises(ValueError, match="12 meses"):
        validate_risk(table.iloc[:11], {"coast"})
    with pytest.raises(ValueError, match="12 meses"):
        validate_risk(table, {"coast", "sierra"})


# --- CHIRPS: climatología por zona (scripts/zone_rainfall.py) ---

SIERRA_MM = [100.0, 150.0, 200.0, 100.0, 20.0, 5.0, 2.0, 4.0, 20.0, 60.0, 50.0, 80.0]
DESERT_MM = [5.0, 6.0, 4.0, 3.0, 8.0, 5.0, 4.0, 5.0, 4.0, 4.0, 6.0, 5.0]  # piso de ruido


def _climatology(**by_zone: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"zone": zone, "month": month, "mm": mm}
            for zone, values in by_zone.items()
            for month, mm in enumerate(values, start=1)
        ]
    )


def test_chirps_profile_is_scaled_to_the_rainiest_month_of_the_zone():
    profiles = chirps_zone_profiles(_climatology(sierra=SIERRA_MM), ZONES.iloc[1:])
    profile = _by_month(profiles, "rain_profile", "sierra")
    assert profile[3] == 1.0
    assert profile[10] == pytest.approx(0.3)


def test_arid_coast_takes_the_shape_of_the_nearest_wet_zone():
    assert sum(DESERT_MM) < ARID_ANNUAL_MM <= sum(SIERRA_MM)
    profiles = chirps_zone_profiles(_climatology(coast=DESERT_MM, sierra=SIERRA_MM), ZONES)
    assert set(profiles.loc[profiles["zone"] == "coast", "profile_zone"]) == {"sierra"}
    assert _by_month(profiles, "rain_profile", "coast") == _by_month(
        profiles, "rain_profile", "sierra"
    )


def test_chirps_zones_must_match_the_catalog():
    with pytest.raises(ValueError, match="mismas zonas"):
        chirps_zone_profiles(_climatology(sierra=SIERRA_MM), ZONES)


def _fail_power() -> tuple[dict, date]:
    raise AssertionError("no debía pedir NASA POWER")


def test_chirps_climatology_is_used_when_it_exists(tmp_path):
    _climatology(coast=DESERT_MM, sierra=SIERRA_MM).assign(
        downloaded_on=date(2026, 12, 3)
    ).to_parquet(tmp_path / CHIRPS_CLIMATOLOGY)
    profiles, source, downloaded_on = zone_profiles(tmp_path, ZONES, _fail_power)
    assert source == SOURCE_CHIRPS
    assert downloaded_on == date(2026, 12, 3)
    assert _by_month(profiles, "rain_profile", "coast")[10] == pytest.approx(0.3)


def test_nasa_power_is_used_without_chirps(tmp_path):
    profiles, source, downloaded_on = zone_profiles(
        tmp_path, ZONES, lambda: (TWO_CELLS, date(2026, 12, 1))
    )
    assert source == SOURCE_POWER
    assert downloaded_on == date(2026, 12, 1)
    assert _by_month(profiles, "rain_profile", "coast")[1] == 0.5
    assert set(_by_month(profiles, "rain_profile", "sierra").values()) == {1.0}
