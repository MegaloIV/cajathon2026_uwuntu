"""Fase del ciclo del negocio: creciente, cima, declive, valle o parejo."""

from datetime import date
from typing import get_args

import numpy as np
import pytest

from app.agent.cycle import FLAT_AMPLITUDE, CyclePhase, business_cycle, evaluation_date, phases
from app.schemas import schedules as schemas

# Pico en marzo y valle en septiembre (índice 0 = enero).
WAVE = 1 + 0.4 * np.cos(2 * np.pi * (np.arange(12) - 2) / 12)


def test_schema_literal_matches():
    assert get_args(schemas.CyclePhase) == get_args(CyclePhase)


def test_wave_has_a_peak_season_a_valley_season_and_slopes_between():
    labels = phases(WAVE)
    assert labels[1:4] == ["peak"] * 3  # febrero a abril, alrededor de marzo
    assert labels[7:10] == ["valley"] * 3  # agosto a octubre, alrededor de septiembre
    assert labels[5] == "falling"  # junio: de la cima al valle
    assert labels[11] == "rising"  # diciembre: del valle a la cima


def test_a_lone_bump_below_the_top_band_is_not_a_peak():
    f = np.array([1.4, 1.3, 1.2, 0.8, 0.95, 0.8, 0.7, 0.6, 0.7, 0.8, 1.0, 1.3])
    labels = phases(f)
    assert labels[4] != "peak"  # mayo sube un poco, pero no es la temporada alta
    assert labels[0] == "peak"
    assert labels[7] == "valley"


def test_almost_flat_business_is_flat():
    nearly_flat = np.ones(12) + np.linspace(0, FLAT_AMPLITUDE / 2, 12)
    assert phases(nearly_flat) == ["flat"] * 12


def test_months_without_income_are_valley():
    f = np.full(12, 1.2)
    f[[0, 1, 2]] = 0.0  # siembra de enero a marzo
    labels = phases(f)
    assert labels[1] == "valley"
    assert labels[3] in ("peak", "rising")


def test_rejects_curves_without_twelve_months():
    with pytest.raises(ValueError, match="12 factores"):
        phases(np.ones(11))


def test_cycle_starts_at_the_evaluation_month_and_wraps_the_year():
    cycle = business_cycle(WAVE, date(2026, 12, 3))
    assert cycle.evaluation_month == "2026-12"
    assert [m.month for m in cycle.months][:2] == ["2026-12", "2027-01"]
    assert cycle.months[-1].month == "2027-11"
    assert cycle.current_phase == "rising"
    assert cycle.months[0].relative_to_evaluation == 1.0
    march = next(m for m in cycle.months if m.month == "2027-03")
    assert march.phase == "peak"
    # Si hoy puede pagar X, en la cima podrá pagar más (la idea de la entrevista).
    assert march.relative_to_evaluation is not None
    assert march.relative_to_evaluation > 1
    assert cycle.amplitude == pytest.approx(0.8, abs=0.01)


def test_without_income_today_there_is_no_relative_capacity():
    f = np.full(12, 1.2)
    f[11] = 0.0  # diciembre sin ingreso
    cycle = business_cycle(f, date(2026, 12, 1))
    assert cycle.current_phase == "valley"
    assert all(m.relative_to_evaluation is None for m in cycle.months)


@pytest.mark.parametrize(
    ("month", "today", "expected"),
    [
        (None, date(2026, 12, 4), date(2026, 12, 4)),
        (12, date(2026, 12, 4), date(2026, 12, 4)),
        (11, date(2026, 12, 4), date(2026, 11, 1)),
        (1, date(2026, 12, 4), date(2026, 1, 1)),
        (12, date(2027, 1, 15), date(2026, 12, 1)),
        (2, date(2027, 1, 15), date(2026, 2, 1)),
    ],
)
def test_evaluation_date_is_the_latest_occurrence_not_after_today(month, today, expected):
    assert evaluation_date(month, today) == expected


@pytest.mark.parametrize("month", [0, 13])
def test_evaluation_date_rejects_invalid_month(month):
    with pytest.raises(ValueError, match=r"fuera de 1..12"):
        evaluation_date(month, date(2026, 12, 4))
