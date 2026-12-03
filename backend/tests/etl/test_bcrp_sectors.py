import re
from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts.bcrp_sectors import (
    SECTORS,
    parse_json,
    parse_period,
    parse_response,
    parse_value,
    seasonal_factors,
)

# Temporada conocida: alta en diciembre-enero, baja a mitad de año.
TRUE_PATTERN = np.array([1.3, 1.1, 1.0, 0.9, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.1, 1.2])
TRUE_PATTERN = TRUE_PATTERN / TRUE_PATTERN.mean()


def _series(first_year: int, last_year: int, shocked_year: int | None = None) -> pd.Series:
    """Serie mensual con tendencia creciente × la temporada conocida."""
    periods = pd.date_range(f"{first_year}-01-01", f"{last_year}-12-01", freq="MS")
    trend = 100 * 1.003 ** np.arange(len(periods))
    values = trend * TRUE_PATTERN[periods.month - 1]
    if shocked_year is not None:
        hit = (periods.year == shocked_year) & (periods.month <= 4)
        values[hit] *= 0.4  # un Niño: la producción se cae de enero a abril
    return pd.Series(values, index=periods)


def test_parse_period_in_spanish():
    assert parse_period("Ene.2024") == date(2024, 1, 1)
    assert parse_period("Set.2019") == date(2019, 9, 1)
    assert parse_period("Dic.2025") == date(2025, 12, 1)


def test_unavailable_value_is_nan():
    assert parse_value("123.5") == 123.5
    assert np.isnan(parse_value("n.d."))


def test_json_ignores_trailing_php_warning():
    text = '{"periods": [{"name": "Ene.2024", "values": ["1.0"]}]}\n<br /><table>Warning</table>'
    payload = parse_json(text)
    df = parse_response(payload, "PN00000AM")
    assert df.to_dict("records") == [
        {"series_id": "PN00000AM", "period": date(2024, 1, 1), "value": 1.0}
    ]


def test_recovers_known_seasonality_despite_trend():
    result = seasonal_factors(_series(2005, 2025), excluded_years=frozenset(), first_year=2006)
    assert result.factors.mean() == pytest.approx(1.0)
    np.testing.assert_allclose(result.factors, TRUE_PATTERN, atol=0.01)


def test_excluded_nino_year_does_not_distort_seasonality():
    series = _series(2005, 2025, shocked_year=2017)
    with_shock = seasonal_factors(series, excluded_years=frozenset(), first_year=2006)
    excluded = seasonal_factors(series, excluded_years=frozenset({2017}), first_year=2006)
    assert with_shock.factors[0] < TRUE_PATTERN[0] - 0.02  # el Niño baja enero si se incluye
    np.testing.assert_allclose(excluded.factors, TRUE_PATTERN, atol=0.01)
    assert excluded.years_used == with_shock.years_used - 1


def test_too_few_years_fails():
    with pytest.raises(ValueError, match="Pocos años"):
        seasonal_factors(_series(2020, 2023), excluded_years=frozenset(), first_year=2020)


def test_sector_catalog_is_consistent():
    sectors = [s.sector for s in SECTORS]
    series = [s.series_id for s in SECTORS]
    assert len(set(sectors)) == len(sectors)
    assert len(set(series)) == len(series)
    assert all(re.fullmatch(r"[a-z0-9_]+", s) for s in sectors)  # como business_types.id
    # los sectores de los giros de demostración tienen serie
    assert {"agriculture", "manufacturing", "retail", "services"} <= set(sectors)
