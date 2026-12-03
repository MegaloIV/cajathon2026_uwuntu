import numpy as np
import pandas as pd
import pytest

from scripts.zone_rainfall import (
    MIN_CLIMATOLOGY_MM,
    analog_anomalies,
    assign_pixels,
    climatology,
    crop_slice,
    decode_months,
    land_mask,
    time_slice,
    validate_climatology,
    zone_series,
)

# Grilla de 2 × 3 píxeles a 0.05°: la columna 0 es mar (sin dato).
LAT = np.array([-8.125, -8.075])
LON = np.array([-79.125, -79.075, -79.025])
SCENARIOS = {1998: "extreme_nino", 2017: "heavy_rains", 2023: "strong_nino"}


def _precip(months: int = 2) -> np.ndarray:
    values = np.arange(months * 6, dtype=float).reshape(months, 2, 3) + 1
    values[:, :, 0] = np.nan
    return values


def _points(**by_zone: tuple[float, float]) -> pd.DataFrame:
    return pd.DataFrame([{"zone": z, "lon": lon, "lat": lat} for z, (lon, lat) in by_zone.items()])


def test_crop_takes_the_pixels_inside_the_box():
    axis = np.arange(-9.975, -6.0, 0.05)
    window = axis[crop_slice(axis, -9.1, -6.8)]
    assert window.min() >= -9.1
    assert window.max() <= -6.8
    with pytest.raises(ValueError, match="no cae"):
        crop_slice(axis, 0.0, 1.0)


def test_chirps_time_axis_is_decoded_into_years_and_months():
    years, months = decode_months(np.array([366.0, 397.0, 16983.0]), "days since 1980-1-1 0:0:0")
    assert years.tolist() == [1981, 1981, 2026]
    assert months.tolist() == [1, 2, 7]


def test_time_window_goes_from_the_normal_to_the_last_analog():
    years = np.repeat(np.arange(1981, 2027), 12)
    months = np.tile(np.arange(1, 13), 2027 - 1981)
    window = time_slice(years, months)
    assert (years[window.start], months[window.start]) == (1991, 1)
    assert (years[window.stop - 1], months[window.stop - 1]) == (2023, 4)
    with pytest.raises(ValueError, match="Faltan meses"):
        time_slice(years[:300], months[:300])


def test_sea_pixels_are_not_land():
    assert land_mask(_precip()).tolist() == [[False, True, True], [False, True, True]]


def test_zone_takes_its_polygon_pixels_or_the_nearest_land_pixel_to_its_point():
    inside = pd.DataFrame({"zone": ["big", "big"], "row": [0, 1], "col": [2, 2]})
    # "small" está más cerca del píxel de mar (col 0) que de tierra: toma la col 1.
    points = _points(big=(-79.03, -8.1), small=(-79.12, -8.08))
    pixels = assign_pixels(inside, points, LAT, LON, land_mask(_precip()))
    big = pixels[pixels["zone"] == "big"]
    small = pixels[pixels["zone"] == "small"]
    assert set(big["pixel_method"]) == {"polygon"}
    assert len(big) == 2
    assert small["row"].tolist() == [1]
    assert small["col"].tolist() == [1]
    assert small["pixel_method"].tolist() == ["point"]


def test_pixels_of_unknown_zones_are_rejected():
    inside = pd.DataFrame({"zone": ["lima"], "row": [0], "col": [1]})
    with pytest.raises(ValueError, match="catálogo"):
        assign_pixels(inside, _points(big=(-79.03, -8.1)), LAT, LON, land_mask(_precip()))


def test_zone_rain_is_the_mean_of_its_pixels():
    precip = _precip()
    pixels = pd.DataFrame({"zone": ["big", "big"], "row": [0, 1], "col": [2, 2]})
    series = zone_series(precip, np.array([2000, 2000]), np.array([1, 2]), pixels)
    assert series["mm"].tolist() == [(3 + 6) / 2, (9 + 12) / 2]
    with pytest.raises(ValueError, match="sin dato"):
        zone_series(precip, np.array([2000, 2000]), np.array([1, 2]), pixels.assign(col=0))


def _series(zone: str, years: range, mm: float, overrides: dict | None = None) -> pd.DataFrame:
    rows = [
        {"zone": zone, "year": y, "month": m, "mm": (overrides or {}).get((y, m), mm)}
        for y in years
        for m in range(1, 13)
    ]
    return pd.DataFrame(rows)


def test_climatology_is_the_1991_2020_mean_of_each_month():
    # 2023 llueve mucho pero no entra en la normal.
    series = _series("z", range(1991, 2024), 10.0, {(1991, 3): 40.0, (2023, 3): 500.0})
    normal = climatology(series)
    validate_climatology(normal, {"z"})
    by_month = dict(zip(normal["month"], normal["mm"], strict=True))
    assert by_month[1] == pytest.approx(10.0)
    assert by_month[3] == pytest.approx(10.0 + 30.0 / 30)


def test_climatology_needs_every_year_of_the_normal():
    series = _series("z", range(1991, 2024), 10.0)
    with pytest.raises(ValueError, match="12 meses"):
        climatology(series.loc[series["year"].to_numpy() != 2005])


def test_anomaly_is_rain_over_climatology_with_a_floor_for_the_desert():
    overrides = {(1998, 2): 30.0, (2017, 3): 4.0}
    sierra = _series("sierra", range(1991, 2024), 10.0, overrides)
    desert = _series("desert", range(1991, 2024), 0.2, overrides)
    series = pd.concat([sierra, desert], ignore_index=True)
    normal = climatology(series)
    analogs = analog_anomalies(series, normal, SCENARIOS)
    assert len(analogs) == 2 * 3 * 4
    row = analogs[(analogs.zone == "sierra") & (analogs.year == 1998) & (analogs.month == 2)]
    clim = 10.0 + 20.0 / 30  # 1998 está dentro de la normal
    assert row["ratio_to_climatology"].item() == pytest.approx(30.0 / clim)
    assert row["scenario"].item() == "extreme_nino"
    desert_row = analogs[(analogs.zone == "desert") & (analogs.year == 2017) & (analogs.month == 3)]
    assert desert_row["climatology_mm"].item() < MIN_CLIMATOLOGY_MM
    assert desert_row["ratio_to_climatology"].item() == pytest.approx(4.0 / MIN_CLIMATOLOGY_MM)
    assert set(analogs["month"]) == {1, 2, 3, 4}


def test_analog_years_need_a_scenario():
    series = _series("z", range(1991, 2024), 10.0)
    with pytest.raises(ValueError, match="escenario"):
        analog_anomalies(series, climatology(series), {1998: "extreme_nino"})
