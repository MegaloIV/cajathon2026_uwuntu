import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.datasets.zone_rainfall_current import (
    RainConfirmation,
    current_season,
    load_zone_rainfall_current,
    rain_for,
)

SEASON = "2026-2027"


def _row(zone: str, year: int, month: int, **changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "zone": zone,
        "season": SEASON,
        "year": year,
        "month": month,
        "rain_mm": 10.0,
        "climatology_mm": 5.0,
        "ratio_to_climatology": 2.0,
        "season_ratio_to_date": 1.5,
        "cumulative_ratio": 2.2 if year == 2027 else None,
        "threshold": 2.0,
        "confirmed": False,
        "arid_coast": True,
        "product": "preliminary",
        "source": "CHIRPS",
        "downloaded_on": "2027-03-03",
    }
    return row | changes


def _rows() -> list[dict[str, object]]:
    return [
        _row("trujillo", 2026, 12),
        _row("trujillo", 2027, 1),
        _row("trujillo", 2027, 2, confirmed=True),
        _row("trujillo", 2027, 3, confirmed=True, product="final"),
        _row("huamachuco", 2027, 2, cumulative_ratio=1.1, threshold=1.75, arid_coast=False),
    ]


def _write(data_dir: Path, where: str, rows: list[dict[str, object]]) -> None:
    folder = data_dir / where
    folder.mkdir(parents=True, exist_ok=True)
    if where == "fallback":
        (folder / "zone_rainfall_current.json").write_text(json.dumps(rows))
    else:
        pd.DataFrame(rows).to_parquet(folder / "zone_rainfall_current.parquet")


@pytest.mark.parametrize("where", ["processed", "fallback"])
def test_reads_processed_or_fallback(tmp_path, where):
    _write(tmp_path, where, _rows())
    signals, notices = load_zone_rainfall_current(tmp_path)
    trujillo = signals["trujillo"]
    assert notices == []
    assert trujillo.season == SEASON
    assert trujillo.last_month == "2027-03"
    assert trujillo.product == "final"  # el del último mes
    assert trujillo.confirmed
    assert trujillo.confirmed_month == "2027-02"  # el primer cierre que llegó al umbral
    assert trujillo.cumulative_ratio == pytest.approx(2.2)
    assert trujillo.arid_coast
    huamachuco = signals["huamachuco"]
    assert not huamachuco.confirmed
    assert huamachuco.confirmed_month is None
    assert huamachuco.threshold == 1.75
    assert not huamachuco.arid_coast


def test_missing_table_leaves_it_empty(tmp_path):
    assert load_zone_rainfall_current(tmp_path) == ({}, [])


def test_months_before_january_have_no_cumulative_ratio(tmp_path):
    _write(tmp_path, "processed", [_row("trujillo", 2026, 11), _row("trujillo", 2026, 12)])
    trujillo = load_zone_rainfall_current(tmp_path)[0]["trujillo"]
    assert trujillo.cumulative_ratio is None
    assert not trujillo.confirmed
    assert trujillo.last_month == "2026-12"


def test_uses_the_latest_season(tmp_path):
    old = [_row("trujillo", 2026 - 1, 12, season="2025-2026", confirmed=False)]
    _write(tmp_path, "processed", [*old, *_rows()])
    assert load_zone_rainfall_current(tmp_path)[0]["trujillo"].season == SEASON


@pytest.mark.parametrize(
    "bad",
    [
        {"rain_mm": -1.0},
        {"rain_mm": float("nan")},
        {"rain_mm": float("inf")},
        {"ratio_to_climatology": None},
        {"threshold": 0.0},
        {"confirmed": True, "cumulative_ratio": 1.0},  # confirmada sin llegar al umbral
        {"confirmed": True, "cumulative_ratio": None},
        {"season": "2026-2028"},
        {"season": "temporada"},
    ],
)
def test_invalid_rows_are_dropped_and_reported(tmp_path, bad):
    rows = [*_rows(), _row("viru", 2027, 2) | bad]
    _write(tmp_path, "processed", rows)
    signals, notices = load_zone_rainfall_current(tmp_path)
    assert "viru" not in signals
    assert "trujillo" in signals
    assert notices
    assert all("zone_rainfall_current" in n for n in notices)


@pytest.mark.parametrize(
    "bad",
    [
        {"month": 13},
        {"zone": None},
        {"product": "magic"},
        {"confirmed": "tal vez"},
        {"confirmed": 2},
    ],
)
def test_cells_of_the_wrong_type_drop_their_row(tmp_path, bad):
    rows = [*_rows(), _row("viru", 2027, 2) | bad]
    _write(tmp_path, "fallback", rows)  # el JSON admite tipos mezclados; el Parquet no
    signals, notices = load_zone_rainfall_current(tmp_path)
    assert "viru" not in signals
    assert "trujillo" in signals
    assert notices


def test_repeated_rows_keep_the_first(tmp_path):
    rows = [_row("viru", 2027, 2, season_ratio_to_date=1.0), _row("viru", 2027, 2)]
    _write(tmp_path, "processed", rows)
    signals, notices = load_zone_rainfall_current(tmp_path)
    assert signals["viru"].season_ratio_to_date == 1.0
    assert any("repetidas" in n for n in notices)


def test_missing_columns_leave_it_unused(tmp_path):
    _write(tmp_path, "processed", [{"zone": "viru", "month": 1}])
    signals, notices = load_zone_rainfall_current(tmp_path)
    assert signals == {}
    assert any("no tiene las columnas" in n for n in notices)


def test_unreadable_file_is_skipped(tmp_path):
    (tmp_path / "processed").mkdir()
    (tmp_path / "processed" / "zone_rainfall_current.parquet").write_text("no es parquet")
    assert load_zone_rainfall_current(tmp_path)[0] == {}


@pytest.mark.parametrize(
    ("today", "label"),
    [
        (date(2026, 11, 1), "2026-2027"),
        (date(2026, 12, 31), "2026-2027"),
        (date(2027, 1, 1), "2026-2027"),
        (date(2027, 10, 31), "2026-2027"),
        (date(2027, 11, 1), "2027-2028"),
    ],
)
def test_current_season_goes_from_november_to_the_next_october(today, label):
    assert current_season(today) == label


def test_a_signal_from_another_season_is_not_used():
    signal = RainConfirmation(
        zone="trujillo",
        season="2025-2026",
        last_month="2026-04",
        season_ratio_to_date=1.0,
        cumulative_ratio=2.5,
        threshold=2.0,
        confirmed=True,
        confirmed_month="2026-02",
        product="final",
        arid_coast=True,
    )
    assert rain_for({"trujillo": signal}, "trujillo", date(2026, 5, 1)) is signal
    assert rain_for({"trujillo": signal}, "trujillo", date(2026, 12, 1)) is None
    assert rain_for({"trujillo": signal}, "viru", date(2026, 5, 1)) is None


@pytest.mark.skipif(
    not (
        Path(__file__).resolve().parents[2] / "data" / "fallback" / "zone_rainfall_current.json"
    ).is_file(),
    reason="todavía no se copió el respaldo con scripts/export_fallback.py",
)
def test_real_fallback_loads_every_zone():
    data = Path(__file__).resolve().parents[2] / "data"
    signals, notices = load_zone_rainfall_current(data)
    assert notices == []
    assert len(signals) == 84
    assert all(s.threshold in (1.75, 2.0) for s in signals.values())
