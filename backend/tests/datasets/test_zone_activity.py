import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.datasets.zone_activity import FLAT, load_zone_activity, zone_seasons

REAL_DATA = Path(__file__).resolve().parents[2] / "data"
SEASON = [0.8, 0.8, 0.9, 1.2, 1.4, 1.2, 1.0, 0.9, 0.9, 1.0, 1.0, 0.9]


def _summary() -> list[dict[str, object]]:
    return [
        {
            "zone": "viru",
            "main_business_type": "agriculture",
            "main_share": 0.6,
            "main_sector": "agriculture",
            "top3": json.dumps(
                [
                    {"business_type": "agriculture", "share": 0.6},
                    {"business_type": "transport", "share": 0.3},
                    {"business_type": "grocery", "share": 0.1},
                ]
            ),
            "hhi": 0.46,
            "seasonal_amplitude": 0.6,
            "identified_companies": 120,
            "reliable": True,
        },
        {
            "zone": "huaso",
            "main_business_type": None,
            "main_share": 0.0,
            "main_sector": None,
            "top3": "[]",
            "hhi": 0.0,
            "seasonal_amplitude": 0.0,
            "identified_companies": 0,
            "reliable": False,
        },
    ]


def _monthly(zones: tuple[str, ...] = ("viru",)) -> list[dict[str, object]]:
    return [{"zone": z, "month": m + 1, "factor": f} for z in zones for m, f in enumerate(SEASON)]


def _write(data_dir: Path, where: str, summary: list, monthly: list | None) -> None:
    folder = data_dir / where
    folder.mkdir(parents=True, exist_ok=True)
    tables = {"zone_main_activity": summary, "zone_activity_seasonality": monthly}
    for name, rows in tables.items():
        if rows is None:
            continue
        if where == "fallback":
            (folder / f"{name}.json").write_text(json.dumps(rows))
        else:
            pd.DataFrame(rows).to_parquet(folder / f"{name}.parquet")


@pytest.mark.parametrize("where", ["processed", "fallback"])
def test_reads_processed_or_fallback(tmp_path, where):
    _write(tmp_path, where, _summary(), _monthly())
    activity = load_zone_activity(tmp_path)
    viru = activity["viru"]
    assert viru.main_business_type == "agriculture"
    assert viru.main_sector == "agriculture"
    assert viru.top3 == (("agriculture", 0.6), ("transport", 0.3), ("grocery", 0.1))
    assert viru.reliable is True
    assert viru.identified_companies == 120
    assert len(viru.seasonality) == 12
    assert sum(viru.seasonality) / 12 == pytest.approx(1.0)
    assert viru.seasonal_amplitude == pytest.approx(max(viru.seasonality) - min(viru.seasonality))


def test_processed_comes_before_fallback(tmp_path):
    _write(tmp_path, "processed", _summary(), _monthly())
    fallback = _summary()
    fallback[0]["main_business_type"] = "fishing"
    _write(tmp_path, "fallback", fallback, _monthly())
    assert load_zone_activity(tmp_path)["viru"].main_business_type == "agriculture"


def test_zone_without_companies_is_unreliable_and_flat(tmp_path):
    _write(tmp_path, "processed", _summary(), _monthly())
    huaso = load_zone_activity(tmp_path)["huaso"]
    assert huaso.main_business_type is None
    assert huaso.top3 == ()
    assert huaso.reliable is False
    assert huaso.seasonality == FLAT
    assert huaso.seasonal_amplitude == 0.0


def test_missing_table_returns_empty_and_logs(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        assert load_zone_activity(tmp_path) == {}
    assert "zone_main_activity" in caplog.text


def test_missing_seasonality_leaves_zones_flat(tmp_path, caplog):
    _write(tmp_path, "processed", _summary(), None)
    with caplog.at_level(logging.WARNING):
        activity = load_zone_activity(tmp_path)
    assert activity["viru"].seasonality == FLAT
    assert activity["viru"].main_business_type == "agriculture"
    assert "zone_activity_seasonality" in caplog.text


def test_incomplete_seasonality_is_ignored(tmp_path):
    _write(tmp_path, "processed", _summary(), _monthly()[:11])
    assert load_zone_activity(tmp_path)["viru"].seasonality == FLAT


def test_table_without_required_columns_is_not_used(tmp_path):
    _write(tmp_path, "processed", [{"zone": "viru", "hhi": 0.2}], _monthly())
    assert load_zone_activity(tmp_path) == {}


def test_versioned_fallback_covers_every_zone():
    activity = load_zone_activity(REAL_DATA)
    zones = pd.read_json(REAL_DATA / "fallback" / "zones.json")["id"].astype(str)
    assert set(activity) == set(zones)
    assert any(a.reliable for a in activity.values())
    assert all(len(a.seasonality) == 12 for a in activity.values())


def test_zone_seasons_converts_to_the_engine_format(tmp_path):
    _write(tmp_path, "processed", _summary(), _monthly())
    seasons = zone_seasons(load_zone_activity(tmp_path))
    viru = seasons["viru"]
    assert isinstance(viru.seasonality, np.ndarray)
    assert viru.seasonality.shape == (12,)
    assert viru.main_sector == "agriculture"
    assert viru.hhi == pytest.approx(0.46)
    assert viru.reliable is True
    assert seasons["huaso"].main_sector is None
    assert seasons["huaso"].reliable is False


def test_zone_seasons_of_nothing_is_empty():
    assert zone_seasons({}) == {}
