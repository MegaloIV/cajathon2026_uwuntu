"""Propiedades (Hypothesis) de las funciones puras del agente: ciclo, plantilla, sustento y
anonimización. Pocos ejemplos por defecto para que la suite siga rápida."""

import dataclasses
import math
import re
from datetime import date
from typing import get_args

import numpy as np
import pytest
from hypothesis import HealthCheck, assume, given, settings, strategies as st

from app.agent import template
from app.agent.anonymize import anonymize
from app.agent.committee import (
    CapacityMonth,
    CommitteeFacts,
    ScheduleSummary,
    template_report,
)
from app.agent.cycle import (
    FLAT_AMPLITUDE,
    HORIZON_MONTHS,
    MIN_INCOME_FACTOR,
    CyclePhase,
    business_cycle,
    phases,
)
from app.agent.explanation import presents_plan_b_as_automatic
from app.domain.contract import EarlyWarning, ScheduleType

FAST = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
PHASES = set(get_args(CyclePhase))

factor = st.floats(min_value=0.0, max_value=50.0, allow_nan=False, allow_infinity=False)
curves = st.lists(factor, min_size=12, max_size=12).map(np.array)
dates = st.dates(min_value=date(1990, 1, 1), max_value=date(2200, 12, 31))


# ---------------------------------------------------------------------------------
# Ciclo del negocio
# ---------------------------------------------------------------------------------


@FAST
@given(curves)
def test_phases_are_twelve_valid_labels(f):
    labels = phases(f)
    assert len(labels) == 12
    assert set(labels) <= PHASES


@FAST
@given(curves)
def test_flat_only_when_the_curve_barely_moves(f):
    labels = phases(f)
    if float(np.ptp(f)) < FLAT_AMPLITUDE:
        assert labels == ["flat"] * 12
    else:
        assert "flat" not in labels
        assert "peak" in labels  # el mejor mes siempre es cima
        assert "valley" in labels  # y el peor, valle
        assert labels[int(np.argmax(f))] == "peak"
        assert labels[int(np.argmin(f))] == "valley"


@FAST
@given(curves, dates)
def test_business_cycle_covers_twelve_consecutive_months(f, evaluation):
    cycle = business_cycle(f, evaluation)
    assert len(cycle.months) == HORIZON_MONTHS
    assert cycle.evaluation_month == f"{evaluation.year:04d}-{evaluation.month:02d}"
    assert cycle.current_phase == cycle.months[0].phase
    assert cycle.amplitude == round(float(np.ptp(f)), 3)
    months = [m.month for m in cycle.months]
    assert len(set(months)) == HORIZON_MONTHS
    assert {int(m[5:]) for m in months} == set(range(1, 13))
    for m in cycle.months:
        assert m.phase in PHASES
        assert math.isfinite(m.factor)


@FAST
@given(curves, dates)
def test_relative_to_evaluation_is_coherent(f, evaluation):
    cycle = business_cycle(f, evaluation)
    today = float(f[evaluation.month - 1])
    first = cycle.months[0].relative_to_evaluation
    if today >= MIN_INCOME_FACTOR:
        assert first == 1.0
        for m in cycle.months:
            assert m.relative_to_evaluation is not None
            assert m.relative_to_evaluation >= 0
            assert math.isfinite(m.relative_to_evaluation)
    else:
        assert all(m.relative_to_evaluation is None for m in cycle.months)


def test_subnormal_income_today_gives_no_ratio_instead_of_infinity():
    """Hallado por Hypothesis: un factor de 2e-309 daba relative_to_evaluation = inf."""
    f = np.array([0.0] * 5 + [2.225073858507203e-309] + [0.0] * 5 + [1.0])
    cycle = business_cycle(f, date(2000, 6, 1))
    assert all(m.relative_to_evaluation is None for m in cycle.months)


@pytest.mark.parametrize("value", [0.0, 1.0, 7.5])
def test_constant_curve_is_flat_even_all_zeros(value):
    cycle = business_cycle(np.full(12, value), date(2027, 6, 1))
    assert cycle.current_phase == "flat"
    assert cycle.amplitude == 0.0


@pytest.mark.parametrize(
    "bad",
    [
        np.array([np.nan] + [1.0] * 11),
        np.array([np.inf] + [1.0] * 11),
        np.array([-np.inf] + [1.0] * 11),
        np.array([-0.5] + [1.0] * 11),
        np.ones(11),
        np.ones(13),
        np.ones((3, 4)),
        np.array(["a"] * 12),
    ],
)
def test_invalid_curves_raise_value_error_in_spanish(bad):
    with pytest.raises(ValueError, match="curva del ciclo"):
        phases(bad)
    with pytest.raises(ValueError, match="curva del ciclo"):
        business_cycle(bad, date(2027, 1, 1))


# ---------------------------------------------------------------------------------
# Plantilla: meses y soles
# ---------------------------------------------------------------------------------


@FAST
@given(st.integers(min_value=0, max_value=9999), st.integers(min_value=1, max_value=12))
def test_month_name_round_trips_every_valid_month(year, number):
    name = template.month_name(f"{year:04d}-{number:02d}")
    assert name.endswith(f" de {year:04d}")
    assert name.split(" de ")[0] in template._MONTH_NAMES


@pytest.mark.parametrize(
    "month",
    ["2027-00", "2027-13", "2027-1", "27-01", "2027/01", "2027-01-15", "", "enero", "2027-0a"],
)
def test_invalid_month_raises_value_error(month):
    with pytest.raises(ValueError, match="Mes inválido"):
        template.month_name(month)


def test_month_zero_is_not_december():
    """Antes, '2027-00' salía como 'diciembre de 2027' (índice -1)."""
    with pytest.raises(ValueError):
        template.month_name("2027-00")


@FAST
@given(st.floats(min_value=-1e12, max_value=1e12, allow_nan=False))
def test_soles_formats_any_finite_amount(amount):
    text = template.soles(amount)
    assert re.fullmatch(r"S/ -?\d{1,3}(,\d{3})*\.\d{2}", text)
    assert text != "S/ -0.00"


@pytest.mark.parametrize("amount", [math.nan, math.inf, -math.inf])
def test_soles_rejects_non_finite_amounts(amount):
    with pytest.raises(ValueError, match="Monto inválido"):
        template.soles(amount)


def test_tiny_negative_rounds_to_zero_without_sign():
    assert template.soles(-0.001) == "S/ 0.00"


# ---------------------------------------------------------------------------------
# Sustento para el comité con hechos extremos
# ---------------------------------------------------------------------------------

money = st.floats(min_value=0.0, max_value=1e7, allow_nan=False, allow_infinity=False)
probability = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
surplus = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False)
kinds: st.SearchStrategy[ScheduleType] = st.sampled_from(["fixed", "seasonal", "seasonal_plan_b"])


def _month(start: date, k: int) -> str:
    year, m0 = divmod(start.year * 12 + start.month - 1 + k, 12)
    return f"{year:04d}-{m0 + 1:02d}"


@st.composite
def summaries(draw: st.DrawFn, kind: ScheduleType, months: list[str]) -> ScheduleSummary:
    low, high = sorted([draw(money), draw(money)])
    return ScheduleSummary(
        kind=kind,
        min_installment=low,
        max_installment=high,
        p_late_weighted=draw(probability),
        p_late_strong_nino=draw(probability),
        lender_pv=draw(money),
        client_total_cost=draw(money),
        recovery_time_months=draw(st.none() | st.integers(min_value=1, max_value=60)),
        grace_months=draw(st.lists(st.sampled_from(months), max_size=3, unique=True)),
        plan_b_offered=kind == "seasonal_plan_b",
    )


@st.composite
def committee_facts(draw: st.DrawFn) -> CommitteeFacts:
    term = draw(st.sampled_from([1, 2, 12, 24, 60]) | st.integers(min_value=1, max_value=60))
    start = draw(dates)
    months = [_month(start, k) for k in range(term)]
    curve = np.array(draw(st.lists(factor, min_size=12, max_size=12)))
    cycle = business_cycle(curve, start)
    labels = phases(curve)
    alpha = draw(st.floats(min_value=0.01, max_value=1.0))
    surpluses = draw(st.lists(surplus, min_size=term, max_size=term))
    capacity = [
        CapacityMonth(
            month=m,
            expected_surplus=round(s, 2),
            max_installment=round(max(0.0, alpha * s), 2),
            installment=draw(money),
            phase=labels[int(m[5:]) - 1],
        )
        for m, s in zip(months, surpluses, strict=True)
    ]
    warning = draw(
        st.none()
        | st.builds(
            EarlyWarning,
            level=st.sampled_from(["low", "medium", "high"]),
            risk_months=st.just(months[:1]),
            max_recommended_term=st.integers(min_value=1, max_value=60),
            recommendation=st.just("Terminar de pagar antes de las lluvias."),
        )
    )
    return CommitteeFacts(
        business_type="Calzado",
        sector=draw(st.sampled_from(["footwear", "sector_sin_nombre"])),
        zone="El Porvenir",
        province="Trujillo",
        zone_exposure=draw(probability),
        zone_main_activity=draw(st.none() | st.just("comercio (30% de las empresas)")),
        amount=draw(st.floats(min_value=1.0, max_value=1e6)),
        term_months=term,
        annual_rate=draw(st.floats(min_value=0.01, max_value=2.99)),
        typical_monthly_income=draw(money),
        fixed_expenses=draw(money),
        other_household_income=draw(money),
        other_debt_payments=draw(money),
        surplus_alpha=alpha,
        enfen_status=draw(st.sampled_from(["inactive", "watch", "alert"])),
        enfen_source="Comunicado oficial de prueba",
        cycle=cycle,
        capacity=capacity,
        chosen=draw(summaries(draw(kinds), months)),
        fixed=draw(summaries("fixed", months)),
        early_warning=warning,
        sources=["Fuente de prueba"],
    )


@FAST
@given(committee_facts())
def test_template_report_is_always_three_clean_paragraphs(facts):
    text = template_report(facts)
    assert len(text.split("\n\n")) == 3
    for junk in ("nan", "inf", "None", "S/ -", "{", "}"):
        assert junk not in text
    assert not presents_plan_b_as_automatic(text)
    if facts.chosen.plan_b_offered:
        assert "se aplica solo si lo acepta" in text


@FAST
@given(committee_facts())
def test_template_report_says_when_there_is_no_capacity(facts):
    # Se construye el caso sin capacidad en vez de filtrarlo con assume (casi nunca sale solo).
    broke = dataclasses.replace(
        facts,
        capacity=[
            dataclasses.replace(c, expected_surplus=-abs(c.expected_surplus), max_installment=0.0)
            for c in facts.capacity
        ],
    )
    assert "no alcanza para pagar en ningún mes" in template_report(broke)


# ---------------------------------------------------------------------------------
# Anonimización
# ---------------------------------------------------------------------------------

# Texto de conversación: palabras comunes, montos, signos y espacios.
words = st.sampled_from(
    [
        "vendo",
        "al",
        "mes",
        "en",
        "diciembre",
        "Asesor:",
        "Cliente:",
        "S/",
        "900",
        "6000",
        "12,000",
        "mi",
        "esposo",
        "señora",
        "me",
        "llamo",
        "Hola",
        "DNI",
        "RUC",
        "Rosa",
        "Quispe",
        "Juan",
        "de",
        "la",
        "Cruz",
        "palta",
        "Caja",
        ",",
        ".",
        ":",
        "\n",
    ]
)
dni = st.from_regex(r"\d{8}", fullmatch=True)
ruc = st.builds(
    lambda p, r: p + r,
    st.sampled_from(["10", "15", "17", "20"]),
    st.from_regex(r"\d{9}", fullmatch=True),
)
texts = st.lists(words | dni | ruc, max_size=40).map(" ".join)


@FAST
@given(texts)
def test_anonymize_is_idempotent(text):
    once = anonymize(text)
    assert anonymize(once) == once


@FAST
@given(texts)
def test_anonymize_never_leaves_a_standalone_dni_or_ruc(text):
    result = anonymize(text)
    assert not re.search(r"(?<!\d)\d{8}(?!\d)", result)
    assert not re.search(r"(?<!\d)(?:10|15|17|20)\d{9}(?!\d)", result)


@FAST
@given(st.text(max_size=300))
def test_anonymize_never_fails_and_never_adds_digits(text):
    result = anonymize(text)
    assert isinstance(result, str)
    assert sum(c.isdigit() for c in result) <= sum(c.isdigit() for c in text)


@FAST
@given(dni, st.sampled_from(["DNI", "dni", "D.N.I.", "documento", "N°", ""]), st.text(max_size=20))
def test_dni_is_masked_whatever_surrounds_it(number, label, noise):
    assume(not any(c.isdigit() for c in noise))
    result = anonymize(f"{noise} {label} {number} {noise}")
    assert number not in result
