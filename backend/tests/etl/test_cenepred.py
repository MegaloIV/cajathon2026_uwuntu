import numpy as np
import pandas as pd
import pytest

from scripts.cenepred import (
    exposure_by_zone,
    household_prior,
    level_score,
    parse_district_households,
    validate_exposure,
)


def test_levels_map_high_over_the_high_risk_threshold():
    scores = level_score(np.array([1, 2, 3, 4, 5, np.nan, 9]))
    assert scores.tolist() == [0.0, 0.25, 0.5, 0.75, 1.0, 0.25, 1.0]


def _flood() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "UBIGEO": ["130101", "130102", "130103"],
            "VIV_2017": [100, 50, 0],
            "viv_sinu": [100, 10, 0],
        }
    )


def _mass_movement() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "UBIGEO": ["130101", "130102", "130103"],
            "VIV_2017": [100, 50, 0],
            "vivsm_ma_a": [0, 40, 0],
        }
    )


def test_household_share_takes_the_larger_hazard_and_handles_empty_districts():
    table = parse_district_households(_flood(), _mass_movement()).set_index("ubigeo")
    assert table.loc["130101", "high_share"] == 1.0
    assert table.loc["130102", "high_share"] == pytest.approx(0.8)
    assert table.loc["130103", "high_share"] == 0.0


def test_household_table_requires_the_cenepred_columns():
    with pytest.raises(ValueError, match="Faltan columnas"):
        parse_district_households(_flood().drop(columns="viv_sinu"), _mass_movement())


def test_household_prior_goes_from_low_to_high():
    assert household_prior(np.array([0.0, 0.5, 1.0])).tolist() == [0.25, 0.5, 0.75]


def _places(zone: str, n: int, flood: float | None, mass: float | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        {"zone": [zone] * n, "flood_level": [flood] * n, "mass_movement_level": [mass] * n}
    )


def _prior(**values: float) -> pd.DataFrame:
    return pd.DataFrame({"zone": list(values), "household_prior": list(values.values())})


def test_many_businesses_outweigh_the_household_prior():
    places = _places("city", 1000, 5)
    out = exposure_by_zone(places, _prior(city=0.25), prior_weight=20).set_index("zone")
    assert out.loc["city", "exposure"] == pytest.approx((1000 + 20 * 0.25) / 1020)
    assert out.loc["city", "exposure_method"] == "cenepred_businesses"


def test_few_businesses_lean_on_the_household_prior():
    out = exposure_by_zone(_places("village", 2, 5), _prior(village=0.25), prior_weight=20)
    row = out.set_index("zone").loc["village"]
    assert row["exposure"] == pytest.approx((2 + 20 * 0.25) / 22)
    assert row["exposure_method"] == "cenepred_households"
    assert row["place_score"] == 1.0


def test_zone_without_businesses_gets_the_prior_not_its_area():
    out = exposure_by_zone(_places("city", 5, 4), _prior(city=0.5, empty=0.6))
    row = out.set_index("zone").loc["empty"]
    assert row["exposure"] == pytest.approx(0.6)
    assert row["n_places"] == 0
    assert np.isnan(row["place_score"])


def test_each_business_counts_its_worst_hazard():
    places = pd.concat(
        [_places("z", 1, 2, 5), _places("z", 1, 4, None), _places("z", 1, None, None)]
    )
    out = exposure_by_zone(places, _prior(z=0.0), prior_weight=0)
    assert out["exposure"].item() == pytest.approx((1.0 + 0.75 + 0.25) / 3)


def test_businesses_outside_the_catalog_are_rejected():
    with pytest.raises(ValueError, match="fuera del catálogo"):
        exposure_by_zone(_places("nowhere", 3, 5), _prior(city=0.5))


def test_validation_requires_one_row_per_zone_within_bounds():
    table = exposure_by_zone(_places("a", 3, 5), _prior(a=0.5, b=0.5))
    validate_exposure(table, expected=2)
    with pytest.raises(ValueError, match="zonas únicas"):
        validate_exposure(table, expected=3)
    with pytest.raises(ValueError, match=r"fuera de 0\.\.1"):
        validate_exposure(table.assign(exposure=[0.5, 1.2]), expected=2)
