import pytest

from app.agent.explanation import (
    PlanBOffer,
    ScheduleToExplain,
    build_user_message,
    explain_for_client,
)
from tests.agent.fake_llm import fake_llm, server_error, timeout_error

PLAN_B = PlanBOffer(
    trigger="ENFEN en alerta o emergencia en la zona",
    activatable_months=["2027-02", "2027-03"],
    minimum_installment=150.0,
    recovery_months=["2027-08"],
    installments_if_accepted=[("2027-01", 0.0), ("2027-02", 150.0), ("2027-03", 150.0)],
)
SCHEDULE = ScheduleToExplain(
    kind="seasonal_plan_b",
    installments=[("2027-01", 0.0, False), ("2027-02", 120.5, True), ("2027-03", 1480.2, False)],
    client_total_cost=1600.7,
    grace_kind="partial",
    grace_months=["2027-01"],
    plan_b=PLAN_B,
)


def test_without_llm_uses_template():
    text, origin = explain_for_client(None, SCHEDULE)
    assert origin == "template"
    assert "Tú decides si lo aceptas" in text


def test_with_llm_returns_its_text():
    llm, messages = fake_llm(text="Pagarás 3 cuotas, de enero a marzo de 2027.")
    text, origin = explain_for_client(llm, SCHEDULE)
    assert (text, origin) == ("Pagarás 3 cuotas, de enero a marzo de 2027.", "llm")
    call = messages.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["output_config"] == {"effort": "low"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"error": timeout_error()},
        {"error": server_error()},
        {"stop_reason": "refusal"},
        {"stop_reason": "max_tokens"},
        {"text": "   "},
        {"text": "Si llega el Niño, el plan B se activa automáticamente."},
        {"text": "Con la alerta, el plan B se aplicará solo en tus meses de lluvia."},
    ],
)
def test_llm_failure_falls_back_to_template(kwargs):
    llm, _ = fake_llm(**kwargs)
    text, origin = explain_for_client(llm, SCHEDULE)
    assert origin == "template"
    assert "Tú decides si lo aceptas" in text


def test_saying_plan_b_is_not_automatic_is_accepted():
    llm, _ = fake_llm(text="El plan B no se activa solo: tú decides si lo aceptas.")
    assert explain_for_client(llm, SCHEDULE)[1] == "llm"


def test_empty_schedule_is_invalid_even_with_llm():
    llm, messages = fake_llm()
    empty = ScheduleToExplain("fixed", [], 0.0, None, [], None)
    with pytest.raises(ValueError):
        explain_for_client(llm, empty)
    assert not messages.calls


def test_message_has_schedule_figures_in_spanish():
    message = build_user_message(SCHEDULE)
    assert "3 cuotas, de enero de 2027 a marzo de 2027" in message
    assert "marzo de 2027: S/ 1,480.20" in message
    assert "febrero de 2027: S/ 120.50 (solo intereses)" in message
    assert "Período de gracia parcial" in message
    assert "se aplica solo si el cliente la acepta" in message
    assert "Cuota mínima en esos meses: S/ 150.00" in message


def test_message_without_plan_b_or_grace():
    fixed = ScheduleToExplain(
        "fixed", [("2027-01", 500.0, False), ("2027-02", 500.0, False)], 1000.0, None, [], None
    )
    message = build_user_message(fixed)
    assert "cuota fija" in message
    assert "Plan B" not in message
    assert "gracia" not in message


def test_text_sent_to_llm_has_no_documents():
    plan_b = PlanBOffer(
        trigger="Emergencia avisada por el titular DNI 45678912, RUC 20123456789",
        activatable_months=["2027-02"],
        minimum_installment=150.0,
        recovery_months=["2027-08"],
        installments_if_accepted=[("2027-02", 150.0)],
    )
    schedule = ScheduleToExplain(
        "seasonal_plan_b", [("2027-02", 300.0, False)], 300.0, None, [], plan_b
    )
    llm, messages = fake_llm()
    explain_for_client(llm, schedule)
    sent = messages.sent_text()
    assert "45678912" not in sent
    assert "20123456789" not in sent
