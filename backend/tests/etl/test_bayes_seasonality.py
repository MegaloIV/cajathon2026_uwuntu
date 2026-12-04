import importlib.util

import numpy as np
import pandas as pd
import pytest

from scripts.bayes_seasonality import (
    MAX_SIGMA,
    OUTLIER_SCALES,
    build_observations,
    load_series,
    seasonal_table,
    typical_months,
    volatility_table,
)
from scripts.bcrp_sectors import SECTORS, seasonal_ratios

PATTERN = np.array([1.3, 1.1, 1.0, 0.9, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.1, 1.2])
PATTERN = PATTERN / PATTERN.mean()


def _long_series(sectors: list[str], first_year: int = 2005, last_year: int = 2016) -> pd.DataFrame:
    """Series largas (sector, period, value): tendencia suave × temporada conocida."""
    periods = pd.date_range(f"{first_year}-01-01", f"{last_year}-12-01", freq="MS")
    values = 100 * 1.003 ** np.arange(len(periods)) * PATTERN[periods.month - 1]
    return pd.concat(
        [pd.DataFrame({"sector": s, "period": periods, "value": values}) for s in sectors],
        ignore_index=True,
    )


def test_seasonal_ratios_are_the_ones_behind_the_factors():
    series = _long_series(["bakery"])
    ratios = seasonal_ratios(
        pd.Series(series["value"].to_numpy(), index=pd.DatetimeIndex(series["period"]))
    )
    assert set(ratios.columns) == {"year", "month", "ratio"}
    assert int(np.min(ratios["year"])) == 2006  # 2005 solo sirve para el promedio móvil
    assert np.all((ratios["ratio"] > 0.5) & (ratios["ratio"] < 2.0))


def test_build_observations_shapes_and_indices():
    sectors = [SECTORS[0].sector, SECTORS[1].sector]
    obs = build_observations(_long_series(sectors))
    assert obs.sectors == tuple(sectors)
    n = len(obs.log_ratio)
    assert n == len(obs.sector) == len(obs.month) == len(obs.year_group)
    assert set(np.unique(obs.sector)) == {0, 1}
    assert obs.month.min() == 0
    assert obs.month.max() == 11
    # cada par (sector, año) pertenece a un solo sector
    assert (obs.year_group_sector[obs.year_group] == obs.sector).all()
    assert len(obs.year_group_sector) == 2 * 11  # 2006 a 2016, dos sectores


def test_log_ratio_is_centered_by_sector():
    obs = build_observations(_long_series([SECTORS[0].sector, SECTORS[1].sector]))
    for s in range(2):
        assert obs.log_ratio[obs.sector == s].mean() == pytest.approx(0.0, abs=1e-12)


def test_excluded_years_do_not_enter():
    clean = _long_series([SECTORS[0].sector], last_year=2019)
    shocked = clean.copy()
    shocked.loc[shocked["period"].dt.year == 2017, "value"] *= 0.4  # un Niño
    # El año excluido se quita antes del promedio móvil: el Niño no deja huella en los demás.
    np.testing.assert_allclose(
        build_observations(shocked).log_ratio, build_observations(clean).log_ratio
    )


def test_sector_with_too_few_years_is_left_out():
    short = _long_series([SECTORS[1].sector], first_year=2005, last_year=2009)
    ok = _long_series([SECTORS[0].sector])
    obs = build_observations(pd.concat([ok, short], ignore_index=True))
    assert obs.sectors == (SECTORS[0].sector,)


def test_build_observations_without_usable_sector_stops():
    with pytest.raises(SystemExit, match="Ningún sector"):
        build_observations(_long_series([SECTORS[0].sector], last_year=2006))


def test_seasonal_table_normalizes_and_orders_months():
    rng = np.random.default_rng(0)
    base = np.log(PATTERN)
    effect = base[None, None, None, :] + rng.normal(0, 0.01, (2, 50, 1, 12))
    table = seasonal_table(("bakery",), effect)
    assert list(table.columns) == ["sector", "month", "factor", "factor_sd"]
    assert table["month"].tolist() == list(range(1, 13))
    assert float(np.mean(table["factor"])) == pytest.approx(1.0, abs=1e-3)
    np.testing.assert_allclose(table["factor"], PATTERN, atol=0.01)
    assert np.all(table["factor_sd"] > 0)


def test_volatility_table_uses_posterior_means_and_stays_in_range():
    sigma_month = np.stack([np.full((2, 10), 0.2), np.full((2, 10), 5.0)], axis=-1)
    sigma_year = np.stack([np.full((2, 10), 0.05), np.full((2, 10), 0.0)], axis=-1)
    table = volatility_table(("a", "b"), sigma_month, sigma_year)
    assert list(table.columns) == ["sector", "sigma_month", "sigma_year"]
    assert table.loc[0, "sigma_month"] == pytest.approx(0.2)
    assert table.loc[0, "sigma_year"] == pytest.approx(0.05)
    assert table.loc[1, "sigma_month"] == MAX_SIGMA  # acotado
    assert table.loc[1, "sigma_year"] > 0  # nunca 0: el motor lo rechazaría


def test_load_series_requires_the_bcrp_etl(tmp_path):
    with pytest.raises(SystemExit, match="bcrp_sectors"):
        load_series(tmp_path)


def test_load_series_reads_the_processed_table(tmp_path):
    (tmp_path / "processed").mkdir()
    series = _long_series(["bakery"])
    series["source"] = "x"
    series.to_parquet(tmp_path / "processed" / "bcrp_series.parquet")
    assert list(load_series(tmp_path).columns) == ["sector", "period", "value"]


@pytest.mark.lento
@pytest.mark.skipif(importlib.util.find_spec("pymc") is None, reason="falta el grupo bayes")
def test_minimal_sampling_recovers_the_pattern():
    from scripts.bayes_seasonality import sample

    series = _long_series([SECTORS[0].sector, SECTORS[1].sector])
    # Con una serie sin ruido las σ tienden a 0 y el muestreo diverge: se agrega ruido.
    noise = np.random.default_rng(0).lognormal(0.0, 0.03, len(series))
    series["value"] = series["value"] * noise
    obs = build_observations(series)
    posterior, diagnostics = sample(obs, draws=150, tune=300, chains=2, seed=1)
    table = seasonal_table(obs.sectors, posterior.month_effect)
    first = table[table["sector"] == obs.sectors[0]]
    np.testing.assert_allclose(first["factor"], PATTERN, atol=0.05)
    assert diagnostics["divergences"] == 0


def test_typical_months_drops_a_one_month_collapse():
    rng = np.random.default_rng(0)
    month = np.tile(np.arange(1, 13), 12)
    log_ratio = np.log(PATTERN[month - 1]) + rng.normal(0, 0.05, len(month))
    log_ratio[30] -= 1.4  # un mes que cae a la cuarta parte: paro o error de la serie
    keep = typical_months(log_ratio, month)
    assert not keep[30]
    assert keep.sum() == len(month) - 1


def test_typical_months_keeps_everything_without_noise():
    month = np.tile(np.arange(1, 13), 5)
    log_ratio = np.log(PATTERN[month - 1])
    assert typical_months(log_ratio, month).all()


def test_typical_months_keeps_ordinary_noise():
    rng = np.random.default_rng(1)
    month = np.tile(np.arange(1, 13), 20)
    log_ratio = rng.normal(0, 0.1, len(month))
    keep = typical_months(log_ratio, month)
    assert keep.mean() > 0.99
    assert OUTLIER_SCALES >= 4  # el filtro solo corta lo que no puede ser ruido


def test_outliers_do_not_enter_the_observations():
    series = _long_series([SECTORS[0].sector])
    clean = build_observations(series)
    rng = np.random.default_rng(2)
    noisy = series.copy()
    noisy["value"] = noisy["value"] * np.exp(rng.normal(0, 0.03, len(noisy)))
    noisy.loc[70, "value"] *= 0.25
    obs = build_observations(noisy)
    assert len(obs.log_ratio) < len(clean.log_ratio)
    assert obs.log_ratio.min() > -0.5
