from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts.bcrp_sectors import SECTORS
from scripts.shock_analogs import (
    Scenario,
    ShockCell,
    analog_drop,
    analog_scenarios,
    build_shock,
    expected_total,
    fill_missing,
    observed_drops,
    ordering_problems,
    window_total,
)

GROWTH = 1.05  # 5 % anual


def _series(first_year=1994, last_year=2025, hits=None):
    """Serie mensual con 5 % de crecimiento anual; `hits` = año → caída de enero a abril."""
    periods = pd.date_range(f"{first_year}-01-01", f"{last_year}-12-01", freq="MS")
    values = 100 * GROWTH ** (periods.year - first_year).to_numpy(dtype=float)
    for year, drop in (hits or {}).items():
        values[(periods.year == year) & (periods.month <= 4)] *= 1 - drop
    return pd.Series(values, index=periods)


def test_window_total_needs_all_four_months():
    s = _series(2000, 2002)
    assert window_total(s, 2001) == pytest.approx(4 * 100 * GROWTH)
    assert window_total(s, 2005) is None
    s[pd.Timestamp(2001, 3, 1)] = np.nan
    assert window_total(s, 2001) is None


def test_expected_follows_trend():
    s = _series()
    assert expected_total(s, 2017) == pytest.approx(window_total(s, 2017))
    assert analog_drop(s, 2017) == pytest.approx(0.0)


@pytest.mark.parametrize(("year", "drop"), [(1998, 0.30), (2017, 0.12), (2023, 0.20)])
def test_known_drop_in_analog_year(year, drop):
    s = _series(hits={year: drop})
    assert analog_drop(s, year) == pytest.approx(drop)


def test_series_that_starts_later_has_no_1998():
    assert analog_drop(_series(first_year=2005), 1998) is None


def test_scenario_averages_analogs_and_clips_growth():
    s = _series(hits={1998: 0.4, 2016: 0.1, 2017: -0.05})
    analogs: dict[int, Scenario] = {
        1998: "extreme_nino",
        2016: "strong_nino",
        2017: "heavy_rains",
    }
    cells = observed_drops(s, analogs)
    assert cells["extreme_nino"].drop == pytest.approx(0.4)
    assert cells["extreme_nino"].analog_years == (1998,)
    # 2017 creció más que su tendencia: caída recortada a 0, el valor crudo se guarda
    assert cells["heavy_rains"].drop == 0.0
    assert cells["heavy_rains"].raw_drop is not None
    assert cells["heavy_rains"].raw_drop < 0


def test_two_analogs_of_same_scenario_are_averaged():
    s = _series(hits={2016: 0.10, 2023: 0.30})
    cells = observed_drops(s, {2016: "strong_nino", 2023: "strong_nino"})
    assert cells["strong_nino"].drop == pytest.approx(0.20)
    assert cells["strong_nino"].analog_years == (2016, 2023)


def test_missing_scenarios_are_interpolated_and_marked():
    observed: dict[str, dict[Scenario, ShockCell]] = {
        "national": {
            "heavy_rains": ShockCell(0.1, 0.1, (2017,)),
            "strong_nino": ShockCell(0.2, 0.2, (2023,)),
            "extreme_nino": ShockCell(0.4, 0.4, (1998,)),
        },
        "regional": {  # sin 1998
            "heavy_rains": ShockCell(0.1, 0.1, (2017,)),
            "strong_nino": ShockCell(0.3, 0.3, (2023,)),
        },
        "gap": {  # sin 2023
            "heavy_rains": ShockCell(0.1, 0.1, (2017,)),
            "extreme_nino": ShockCell(0.5, 0.5, (1998,)),
        },
    }
    filled = fill_missing(observed)
    assert filled["national"]["normal"].drop == 0.0
    # entre vecinos: promedio
    assert filled["gap"]["strong_nino"].drop == pytest.approx(0.3)
    assert filled["gap"]["strong_nino"].assumed is not None
    # el más alto: vecino de abajo × razón extreme/strong de los sectores que tienen ambos
    ratio = 0.4 / 0.2
    assert filled["regional"]["extreme_nino"].drop == pytest.approx(0.3 * ratio)
    assert filled["regional"]["extreme_nino"].assumed is not None
    assert filled["national"]["extreme_nino"].assumed is None


def test_build_shock_covers_every_sector_and_scenario():
    hits = {1998: 0.30, 2017: 0.10, 2023: 0.20}
    rows = []
    for sec in SECTORS:
        s = _series(hits=hits)
        rows.append(pd.DataFrame({"series_id": sec.series_id, "period": s.index, "value": s}))
    series = pd.concat(rows, ignore_index=True)
    analogs: dict[int, Scenario] = {
        1998: "extreme_nino",
        2017: "heavy_rains",
        2023: "strong_nino",
    }
    shock = build_shock(series, analogs, date(2026, 12, 3))
    assert len(shock) == 4 * len(SECTORS)
    rows = shock.to_dict("records")
    normal = [r for r in rows if r["scenario"] == "normal"]
    assert all(r["drop"] == 0 and r["n_analogs"] == 0 for r in normal)
    extreme = [r for r in rows if r["scenario"] == "extreme_nino"]
    assert [r["drop"] for r in extreme] == pytest.approx([0.30] * len(SECTORS))
    assert all(r["analog_years"] == "1998" for r in extreme)
    assert ordering_problems(shock) == []


def test_ordering_problems_are_reported():
    shock = pd.DataFrame(
        {
            "scenario": ["heavy_rains", "strong_nino", "extreme_nino"],
            "sector": ["retail"] * 3,
            "drop": [0.2, 0.1, 0.3],
        }
    )
    problems = ordering_problems(shock)
    assert any("strong_nino" in p for p in problems)
    assert any("retail" in p for p in problems)


def test_analogs_are_classified_by_icen_not_by_fame():
    summers = pd.DataFrame(
        {
            "summer": [1998, 2017, 2023],
            "scenario": ["extreme_nino", "heavy_rains", "strong_nino"],
        }
    )
    assert analog_scenarios(summers) == {
        1998: "extreme_nino",
        2017: "heavy_rains",
        2023: "strong_nino",
    }
    with pytest.raises(ValueError, match="sin clasificar"):
        analog_scenarios(summers.loc[summers["summer"] != 2017])
