"""Sustento para el comité de créditos: cifras del motor, redacción del LLM o plantilla."""

import dataclasses
from datetime import date
from typing import cast

import pytest

from app.agent.committee import (
    CommitteeFacts,
    PlanBEffect,
    build_facts,
    build_user_message,
    committee_report,
    data_sources,
    template_report,
)
from app.agent.cycle import business_cycle, phases
from app.domain.cash_flow import expected_surplus
from app.domain.contract import SCENARIOS, LoanRequest, ScheduleType
from app.domain.engine import generate_schedules
from app.domain.season import monthly_factors
from tests.agent.fake_llm import fake_llm, server_error, timeout_error


def _facts(
    req: LoanRequest,
    ctx,
    parameters,
    chosen: ScheduleType = "seasonal",
    activity: tuple[str, float] | None = None,
) -> CommitteeFacts:
    result = generate_schedules(req, "alert", ctx, parameters)
    factors = monthly_factors(req.profile, ctx.seasonality[req.business_type])
    return build_facts(
        request=req,
        result=result,
        chosen=chosen,
        cycle=business_cycle(factors, date(2026, 12, 3)),
        cycle_phases={m + 1: phase for m, phase in enumerate(phases(factors))},
        normal_surplus=expected_surplus(req, ctx)[SCENARIOS.index("normal")],
        surplus_alpha=parameters.surplus_alpha,
        business_type="Calzado",
        sector="footwear",
        zone="El Porvenir",
        province="Trujillo",
        zone_exposure=0.99,
        main_activity=activity,
        enfen_source="Comunicado Oficial ENFEN N.° 21-2026",
        is_demo=False,
    )


@pytest.fixture
def facts(shoemaker_request, ctx, parameters) -> CommitteeFacts:
    return _facts(shoemaker_request, ctx, parameters, activity=("Construcción", 0.28))


def test_facts_come_from_the_engine(facts, shoemaker_request, parameters):
    assert facts.chosen.kind == "seasonal"
    assert facts.fixed.kind == "fixed"
    assert len(facts.capacity) == shoemaker_request.term_months
    for month in facts.capacity:
        assert month.max_installment == pytest.approx(
            max(0.0, parameters.surplus_alpha * month.expected_surplus), abs=0.02
        )
    assert facts.zone_main_activity is not None
    assert facts.zone_main_activity.startswith("Construcción (28%")


def test_template_covers_profile_cycle_capacity_and_comparison(facts, parameters):
    text = template_report(facts)
    paragraphs = text.split("\n\n")
    assert len(paragraphs) == 3
    assert "El Porvenir" in paragraphs[0]
    assert "cuero y calzado" in paragraphs[0]  # sector del BCRP en español
    assert "Construcción" in paragraphs[0]
    assert "diciembre de 2026" in paragraphs[0]  # mes de la evaluación
    alpha = f"{parameters.surplus_alpha:.0%}"
    assert f"cuota máxima ({alpha} del excedente esperado)" in paragraphs[1]
    assert "Frente a la cuota fija" in paragraphs[2]
    assert "alerta (Comunicado" in paragraphs[2]


def test_plan_b_is_presented_as_an_offer(shoemaker_request, ctx, parameters):
    facts = _facts(shoemaker_request, ctx, parameters, chosen="seasonal_plan_b")
    if not facts.chosen.plan_b_offered:
        pytest.skip("El motor no ofrece plan B en este caso")
    assert "se aplica solo si lo acepta" in template_report(facts)


def test_without_llm_uses_template(facts):
    text, origin = committee_report(None, facts)
    assert (text, origin) == (template_report(facts), "template")


def test_llm_only_writes_with_the_engine_figures(facts):
    llm, messages = fake_llm(text="El cliente tiene un taller de calzado en El Porvenir.")
    text, origin = committee_report(llm, facts)
    assert origin == "llm"
    assert text.startswith("El cliente tiene")
    sent = messages.sent_text()
    assert "No cambies, recalcules ni propongas cuotas" in sent
    assert "Cronograma propuesto: estacional" in sent
    assert "Probabilidad de atraso: cuota fija" in sent


def test_facts_have_no_personal_data():
    fields = {f.name for f in dataclasses.fields(CommitteeFacts)}
    assert not fields & {"name", "client_name", "dni", "ruc", "document"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"error": timeout_error()},
        {"error": server_error()},
        {"stop_reason": "max_tokens"},
        {"text": " "},
        {"text": "Con la alerta, el plan B se activa automáticamente."},
    ],
)
def test_llm_failure_falls_back_to_template(facts, kwargs):
    llm, _ = fake_llm(**kwargs)
    assert committee_report(llm, facts) == (template_report(facts), "template")


def test_unknown_schedule_is_a_value_error(shoemaker_request, ctx, parameters):
    with pytest.raises(ValueError, match="no devolvió"):
        _facts(shoemaker_request, ctx, parameters, chosen=cast(ScheduleType, "weekly"))


@pytest.mark.parametrize(
    ("before", "after", "phrase"),
    [
        (0.09, 0.04, "baja de 9% a 4%"),
        (0.01, 0.04, "sube de 1% a 4%"),
        (0.041, 0.039, "se mantiene en 4%"),
    ],
)
def test_risk_sentence_says_the_real_direction(facts, before, after, phrase):
    chosen = dataclasses.replace(facts.chosen, p_late_weighted=after)
    fixed = dataclasses.replace(facts.fixed, p_late_weighted=before)
    text = template_report(dataclasses.replace(facts, chosen=chosen, fixed=fixed))
    assert f"la probabilidad de atraso {phrase}" in text


def test_report_states_plan_b_effect_when_offered(facts):
    chosen = dataclasses.replace(facts.chosen, plan_b_offered=True)
    effect = PlanBEffect(
        pressure_before=0.29, pressure_after=0.24, p_late_before=0.01, p_late_after=0.02
    )
    text = template_report(dataclasses.replace(facts, chosen=chosen, plan_b_effect=effect))
    assert "la presión de pago baja de 29% a 24%" in text
    assert "la probabilidad de atraso sube de 1% a 2%" in text


def test_months_over_capacity_are_flagged(facts):
    first = facts.capacity[0]
    over = dataclasses.replace(first, installment=first.max_installment + 500)
    text = template_report(dataclasses.replace(facts, capacity=[over, *facts.capacity[1:]]))
    assert "la cuota supera la cuota máxima" in text


def test_no_capacity_warning_when_every_month_fits(facts):
    fits = [
        dataclasses.replace(c, installment=min(c.installment, c.max_installment))
        for c in facts.capacity
    ]
    assert "supera la cuota máxima" not in template_report(
        dataclasses.replace(facts, capacity=fits)
    )


def test_template_says_income_was_evaluated_in_a_month(facts):
    typical = template_report(facts)
    assert "ingreso típico" in typical
    assert "evaluado en" not in typical
    evaluated = dataclasses.replace(facts, evaluation_month=11)
    text = template_report(evaluated)
    assert "ingreso evaluado en noviembre" in text
    assert "ingreso típico" not in text
    assert "Ingreso evaluado en noviembre" in build_user_message(evaluated)


def test_sources_mention_zone_season_and_supplier_only_when_they_apply():
    plain = data_sources("footwear", "ENFEN", False)
    assert not any("actividad principal de la zona" in s for s in plain)
    assert not any("proveedor" in s for s in plain)
    full = data_sources("footwear", "ENFEN", False, 0.35, True)
    assert any("actividad principal de la zona" in s and "35%" in s for s in full)
    assert any("rubro proveedor" in s for s in full)


def test_demo_sources_ignore_zone_season_and_supplier():
    assert data_sources("footwear", "ENFEN", True, 0.4, True) == [
        "Datos de demostración: todavía no hay catálogo real cargado"
    ]
