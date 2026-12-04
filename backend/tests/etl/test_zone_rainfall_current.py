import math
import urllib.error
import urllib.request
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
import pytest

from scripts.zone_rainfall import MIN_CLIMATOLOGY_MM
from scripts.zone_rainfall_current import (
    ARID_THRESHOLD,
    FINAL_URL,
    WET_THRESHOLD,
    NoMonthsError,
    arid_zones,
    crop_north_up_grid,
    same_grid,
    season_label,
    season_months,
    season_table,
    stack_months,
    validate_season,
    window_slice,
)

# Climatología sintética: la zona árida llueve 2 mm al mes; la húmeda, 100 mm de enero a abril.
NORMAL = pd.DataFrame(
    [{"zone": "coast", "month": m, "mm": 2.0} for m in range(1, 13)]
    + [{"zone": "sierra", "month": m, "mm": 100.0 if m <= 4 else 10.0} for m in range(1, 13)]
)
SEASON_MONTHS = [(2026, 11), (2026, 12), (2027, 1), (2027, 2), (2027, 3), (2027, 4)]


def _series(coast: list[float], sierra: list[float]) -> pd.DataFrame:
    rows = []
    for zone, values in (("coast", coast), ("sierra", sierra)):
        rows += [
            {"zone": zone, "year": y, "month": m, "mm": mm}
            for (y, m), mm in zip(SEASON_MONTHS, values, strict=False)
        ]
    return pd.DataFrame(rows)


def _table(coast: list[float], sierra: list[float]) -> pd.DataFrame:
    series = _series(coast, sierra)
    products = {
        (int(y), int(m)): "final" for y, m in zip(series["year"], series["month"], strict=True)
    }
    return season_table(series, NORMAL, {"coast"}, 2026, products)


def _values(table: pd.DataFrame, column: str, **where: object) -> list[Any]:
    """Los valores de una columna en las filas que cumplen `where`."""
    records = table.to_dict("records")
    return [r[column] for r in records if all(r[k] == v for k, v in where.items())]


def _row(table: pd.DataFrame, zone: str, year: int, month: int) -> dict[Any, Any]:
    matches = [
        r
        for r in table.to_dict("records")
        if (r["zone"], r["year"], r["month"]) == (zone, year, month)
    ]
    return matches[0]


@pytest.mark.parametrize(
    ("today", "start", "last"),
    [
        (date(2026, 12, 4), 2026, (2026, 11)),  # la temporada recién empieza
        (date(2027, 3, 10), 2026, (2027, 2)),
        (date(2027, 1, 2), 2026, (2026, 12)),
        (date(2027, 6, 15), 2026, (2027, 4)),  # fuera de temporada: la última completa
        (date(2026, 11, 20), 2025, (2026, 4)),  # noviembre sin mes completo: la anterior
    ],
)
def test_season_runs_from_november_to_the_last_full_month(today, start, last):
    start_year, months = season_months(today)
    assert start_year == start
    assert months[0] == (start, 11)
    assert months[-1] == last
    assert months == sorted(months)


def test_season_can_be_chosen_and_must_have_months():
    assert season_months(date(2026, 12, 4), 2025)[1][-1] == (2026, 4)
    with pytest.raises(ValueError, match="todavía no tiene meses"):
        season_months(date(2026, 12, 4), 2027)
    assert season_label(2026) == "2026-2027"


def test_window_picks_the_contiguous_months_in_the_file():
    years = np.repeat([2026], 10)
    months = np.arange(1, 11)
    chosen = window_slice(years, months, [(2026, 3), (2026, 4), (2026, 11)])
    assert (chosen.start, chosen.stop) == (2, 4)
    with pytest.raises(NoMonthsError):
        window_slice(years, months, [(2027, 1)])
    with pytest.raises(ValueError, match="contiguos"):
        window_slice(years, months, [(2026, 1), (2026, 5)])


def test_north_up_grid_is_cropped_flipped_and_nodata_becomes_nan():
    # Grilla de 0.05° que empieza en (-80, -6): 80 columnas y 80 filas; el sur queda abajo.
    data = np.tile(np.arange(80, dtype=float)[:, None], (1, 80))  # la fila = su índice
    data[0, 0] = -9999.0
    cropped, lat, lon = crop_north_up_grid(data, west=-80.0, north=-6.0, step=0.05)
    assert np.all(np.diff(lat) > 0)
    assert lat.min() >= -9.1
    assert lon.min() >= -79.8
    assert lon.max() <= -76.8
    assert cropped.shape == (len(lat), len(lon))
    # La fila más al sur del recorte es la de mayor índice dentro del recuadro.
    assert cropped[0, 0] > cropped[-1, 0]
    assert not np.isnan(cropped).any()  # el -9999 estaba fuera del recuadro


def test_nodata_inside_the_box_is_nan():
    data = np.ones((80, 80))
    data[40, 40] = -9999.0
    cropped, _, _ = crop_north_up_grid(data, west=-80.0, north=-6.0, step=0.05)
    assert np.isnan(cropped).sum() == 1


def test_grid_must_be_two_dimensional():
    with pytest.raises(ValueError, match="dos dimensiones"):
        crop_north_up_grid(np.ones((2, 2, 2)), -80.0, -6.0, 0.05)


def test_stack_sorts_months_and_rejects_repeats_or_other_grids():
    lat, lon = np.array([-8.0, -7.95]), np.array([-79.0, -78.95, -78.9])
    grid = np.ones((2, 3), dtype="float32")
    stacked = stack_months(
        [((2026, 12), "preliminary", grid), ((2026, 11), "final", grid)], lat, lon
    )
    assert stacked["month"].tolist() == [11, 12]
    assert stacked["product"].tolist() == ["final", "preliminary"]
    assert stacked["precip"].shape == (2, 2, 3)
    with pytest.raises(ValueError, match="repetidos"):
        stack_months([((2026, 11), "final", grid), ((2026, 11), "final", grid)], lat, lon)
    with pytest.raises(ValueError, match="misma grilla"):
        stack_months([((2026, 11), "final", np.ones((3, 3), dtype="float32"))], lat, lon)
    with pytest.raises(ValueError, match="ningún mes"):
        stack_months([], lat, lon)


def test_same_grid_tolerates_rounding_but_not_a_shift():
    lat, lon = np.array([-8.0, -7.95]), np.array([-79.0, -78.95])
    assert same_grid((lat, lon), (lat + 1e-5, lon))
    assert not same_grid((lat, lon), (lat + 0.025, lon))
    assert not same_grid((lat, lon), (lat[:1], lon))


def test_arid_zones_are_those_with_little_rain_in_the_year():
    assert arid_zones(NORMAL) == {"coast"}


def test_ratio_uses_the_climatology_of_each_month_with_the_floor():
    table = _table([2.0, 4.0, 0.0, 0.0, 0.0, 0.0], [10.0, 20.0, 100.0, 100.0, 100.0, 100.0])
    assert _row(table, "coast", 2026, 12)["ratio_to_climatology"] == pytest.approx(2.0)
    assert _row(table, "sierra", 2026, 11)["ratio_to_climatology"] == pytest.approx(1.0)
    # Con climatología menor a 1 mm el divisor es 1 mm.
    low = NORMAL.assign(mm=0.1)
    series = _series([3.0] * 6, [3.0] * 6)
    products = {
        (int(y), int(m)): "final" for y, m in zip(series["year"], series["month"], strict=True)
    }
    floored = season_table(series, low, set(), 2026, products)
    assert floored["ratio_to_climatology"].tolist()[0] == pytest.approx(3.0 / MIN_CLIMATOLOGY_MM)


def test_season_ratio_accumulates_from_november():
    table = _table([4.0, 4.0, 2.0, 2.0, 2.0, 2.0], [10.0, 10.0, 100.0, 100.0, 100.0, 100.0])
    # Costa: 8 mm de noviembre y diciembre frente a 4 normales.
    assert _row(table, "coast", 2026, 12)["season_ratio_to_date"] == pytest.approx(2.0)
    assert _row(table, "coast", 2027, 1)["season_ratio_to_date"] == pytest.approx(10 / 6)


def test_cumulative_ratio_starts_in_january():
    table = _table([9.0] * 6, [10.0] * 6)
    assert all(math.isnan(v) for v in _values(table, "cumulative_ratio", year=2026))
    assert not any(_values(table, "confirmed", year=2026))
    assert _row(table, "coast", 2027, 1)["cumulative_ratio"] == pytest.approx(4.5)
    assert _row(table, "coast", 2027, 2)["cumulative_ratio"] == pytest.approx(4.5)


def test_arid_coast_needs_twice_the_normal_and_the_rest_one_and_three_quarters():
    # Desde enero: 4 mm contra 2 normales (2.0 veces) en la costa; 175 contra 100 en la sierra.
    table = _table([0.0, 0.0, 4.0, 4.0, 4.0, 4.0], [0.0, 0.0, 175.0, 175.0, 175.0, 175.0])
    for zone, threshold in (("coast", ARID_THRESHOLD), ("sierra", WET_THRESHOLD)):
        assert set(_values(table, "threshold", zone=zone)) == {threshold}
    assert _row(table, "coast", 2027, 2)["confirmed"]
    assert _row(table, "sierra", 2027, 2)["confirmed"]
    just_below = _table([0.0, 0.0, 3.9, 3.9, 3.9, 3.9], [0.0, 0.0, 174.0, 174.0, 174.0, 174.0])
    assert not any(just_below["confirmed"].tolist())


def test_confirmation_is_only_measured_at_the_close_of_february_march_or_april():
    table = _table([0.0, 0.0, 40.0, 0.0, 0.0, 0.0], [0.0] * 6)
    assert _row(table, "coast", 2027, 1)["cumulative_ratio"] > ARID_THRESHOLD
    assert not _row(table, "coast", 2027, 1)["confirmed"]  # enero solo da falsas alarmas
    assert _row(table, "coast", 2027, 2)["confirmed"]  # sigue por encima al cierre de febrero


def test_a_season_with_only_november_has_no_confirmation():
    series = _series([50.0], [500.0])
    table = season_table(series, NORMAL, {"coast"}, 2026, {(2026, 11): "preliminary"})
    assert len(table) == 2
    assert not any(table["confirmed"].tolist())
    assert all(math.isnan(v) for v in table["cumulative_ratio"].tolist())
    assert set(table["product"]) == {"preliminary"}
    assert set(table["season"]) == {"2026-2027"}


def test_season_table_rejects_months_without_climatology():
    series = _series([1.0], [1.0])
    with pytest.raises(ValueError, match="sin climatología"):
        season_table(series, NORMAL.query("month != 11"), set(), 2026, {(2026, 11): "final"})


def test_validation_checks_zones_months_and_values():
    table = _table([1.0] * 6, [1.0] * 6)
    validate_season(table, {"coast", "sierra"})
    with pytest.raises(ValueError, match="todas las zonas"):
        validate_season(table, {"coast", "sierra", "other"})
    with pytest.raises(ValueError, match="distinta cantidad"):
        validate_season(table.iloc[1:], {"coast", "sierra"})
    broken = table.assign(rain_mm=np.where(table.index == 0, np.nan, table["rain_mm"]))
    with pytest.raises(ValueError, match="vacías"):
        validate_season(broken, {"coast", "sierra"})


@pytest.mark.lento
def test_chc_still_publishes_the_final_netcdf_by_year():
    url = FINAL_URL.format(year=2025)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:  # noqa: S310
            assert r.status == 200
            assert int(r.headers["Content-Length"]) > 1_000_000
    except urllib.error.HTTPError as e:
        pytest.fail(f"CHC cambió la ruta del NetCDF por año: {e}")
    except OSError:
        pytest.skip("sin conexión a data.chc.ucsb.edu")
