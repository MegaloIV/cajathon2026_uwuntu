"""Récord en las centrales de riesgo, eventos esperados y vista simple en POST /schedules."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agent.deps import get_llm
from app.api.credit_assessment import (
    P_LATE_AMBER,
    adjust_early_warning,
    bureau_finding,
    events_for_committee,
    p_late_light,
    recommended_schedule,
)
from app.domain.contract import EarlyWarning, Schedule, ScheduleResult
from app.main import create_app
from app.schemas.schedules import (
    MAX_EXPECTED_EVENTS,
    CreditBureauModel,
    ScheduleRequest,
)
from tests.agent.fake_llm import fake_llm
from tests.api.conftest import offline_settings

SCHEDULES = "/api/v1/schedules"
COMMITTEE = "/api/v1/schedules/committee-report"
DESCRIPTION = "Obra de la pista frente al taller"
EVENT = {
    "description": DESCRIPTION,
    "start_month": "2027-07",
    "duration_months": 1,
    "income_change_percent": -50,
}


def _post(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = client.post(SCHEDULES, json=body)
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------------
# Validación (modelos estrictos y límites)
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "event",
    [
        {**EVENT, "description": "x" * 81},
        {**EVENT, "description": ""},
        {**EVENT, "description": "   \n "},
        {**EVENT, "income_change_percent": 0},
        {**EVENT, "income_change_percent": 20},
        {**EVENT, "income_change_percent": -101},
        {**EVENT, "income_change_percent": "-30"},
        {**EVENT, "duration_months": 0},
        {**EVENT, "duration_months": 61},
        {**EVENT, "duration_months": 1.5},
        {**EVENT, "duration_months": "2"},
        {**EVENT, "start_month": "2027-13"},
        {**EVENT, "start_month": "1999-07"},
        {**EVENT, "extra": 1},
        {k: v for k, v in EVENT.items() if k != "description"},
    ],
)
def test_invalid_event_is_rejected(client, valid_payload, event):
    response = client.post(SCHEDULES, json={**valid_payload, "expected_events": [event]})
    assert response.status_code == 422


def test_too_many_events_are_rejected(client, valid_payload):
    events = [EVENT] * (MAX_EXPECTED_EVENTS + 1)
    response = client.post(SCHEDULES, json={**valid_payload, "expected_events": events})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "bureau",
    [
        {"sbs_rating": "dudoso"},
        {"sbs_rating": "CPP"},
        {"sbs_rating": "cpp", "has_overdue_debts": "yes"},
        {"sbs_rating": "cpp", "has_overdue_debts": 1},
        {"has_overdue_debts": True},
        {"sbs_rating": "cpp", "name": "Juan"},
    ],
)
def test_invalid_credit_bureau_is_rejected(client, valid_payload, bureau):
    response = client.post(SCHEDULES, json={**valid_payload, "credit_bureau": bureau})
    assert response.status_code == 422


def test_event_at_the_limits_is_accepted(client, valid_payload):
    event = {**EVENT, "description": "x" * 80, "duration_months": 60, "income_change_percent": -1}
    _post(client, {**valid_payload, "expected_events": [event]})


def test_event_months_become_income_adjustments(valid_payload):
    event = {**EVENT, "start_month": "2027-11", "duration_months": 3, "income_change_percent": -30}
    request = ScheduleRequest.model_validate({**valid_payload, "expected_events": [event]})
    adjustments = request.to_domain().income_adjustments
    assert [m for m, _ in adjustments] == ["2027-11", "2027-12", "2028-01"]
    assert all(f == pytest.approx(0.7) for _, f in adjustments)


# ---------------------------------------------------------------------------------
# Eventos esperados: llegan al motor
# ---------------------------------------------------------------------------------


def test_event_of_minus_50_percent_raises_p_late(client, valid_payload):
    base = _post(client, valid_payload)
    hit = _post(client, {**valid_payload, "expected_events": [EVENT]})
    base_fixed, hit_fixed = base["schedules"][0], hit["schedules"][0]
    assert hit_fixed["p_late_weighted"] > base_fixed["p_late_weighted"]
    assert hit_fixed["p_payment_pressure_weighted"] >= base_fixed["p_payment_pressure_weighted"]
    assert hit["schedules"][1]["installments"] != base["schedules"][1]["installments"]
    assert any("1 evento" in r for r in hit["summary"]["reasons"])


def test_event_outside_the_term_only_gives_a_notice(client, valid_payload):
    base = _post(client, valid_payload)
    event = {**EVENT, "start_month": "2029-01"}
    late = _post(client, {**valid_payload, "expected_events": [event]})
    assert late["schedules"] == base["schedules"]
    assert any("fuera del plazo" in n for n in late["notices"])


# ---------------------------------------------------------------------------------
# Centrales de riesgo: alerta temprana y recomendación
# ---------------------------------------------------------------------------------


def test_cpp_raises_the_early_warning_with_a_reason(client, valid_payload):
    base = _post(client, valid_payload)
    cpp = _post(client, {**valid_payload, "credit_bureau": {"sbs_rating": "cpp"}})
    levels = ["low", "medium", "high"]
    assert levels.index(cpp["early_warning"]["level"]) > levels.index(
        base["early_warning"]["level"]
    )
    assert any("CPP" in r for r in cpp["early_warning"]["reasons"])
    assert "CPP" in cpp["early_warning"]["recommendation"]
    assert cpp["summary"]["light"] != "green"
    assert cpp["summary"]["decision"] == "grant_with_care"


def test_cpp_creates_an_early_warning_where_the_zone_has_none(client, valid_payload):
    body = {**valid_payload, "zone": "trujillo_cercado"}
    assert _post(client, body)["early_warning"] is None
    warning = _post(client, {**body, "credit_bureau": {"sbs_rating": "cpp"}})["early_warning"]
    assert warning["level"] == "medium"
    assert warning["risk_months"] == []
    assert warning["max_recommended_term"] == valid_payload["term_months"]


def test_normal_rating_changes_nothing(client, valid_payload):
    base = _post(client, valid_payload)
    normal = _post(client, {**valid_payload, "credit_bureau": {"sbs_rating": "normal"}})
    assert normal["early_warning"]["level"] == base["early_warning"]["level"]
    assert normal["summary"] == base["summary"]


def test_overdue_debts_raise_the_warning_even_with_normal_rating(client, valid_payload):
    body = {**valid_payload, "zone": "trujillo_cercado"}
    bureau = {"sbs_rating": "normal", "has_overdue_debts": True}
    data = _post(client, {**body, "credit_bureau": bureau})
    assert data["early_warning"]["level"] == "medium"
    assert any("deudas vencidas" in r for r in data["summary"]["reasons"])


@pytest.mark.parametrize("rating", ["doubtful", "loss"])
def test_doubtful_or_loss_recommends_not_granting(client, valid_payload, rating):
    body = {**valid_payload, "zone": "trujillo_cercado", "credit_bureau": {"sbs_rating": rating}}
    data = _post(client, body)
    assert data["early_warning"]["level"] == "high"
    assert data["early_warning"]["recommendation"].startswith("No otorgar")
    assert data["summary"]["light"] == "red"
    assert data["summary"]["decision"] == "refer_to_committee"
    assert "derivar a comité" in data["summary"]["recommendation"]


def test_low_risk_case_is_green_with_the_recommended_installment(client, valid_payload):
    data = _post(client, {**valid_payload, "zone": "trujillo_cercado"})
    summary = data["summary"]
    chosen = next(s for s in data["schedules"] if s["kind"] == summary["recommended_schedule"])
    assert chosen["p_late_weighted"] < P_LATE_AMBER
    assert summary["light"] == "green"
    assert summary["decision"] == "grant"
    amounts = [q["amount"] for q in chosen["installments"]]
    assert summary["min_installment"] == pytest.approx(min(amounts))
    assert summary["max_installment"] == pytest.approx(max(amounts))


def test_each_schedule_brings_its_light_by_p_late(client, valid_payload):
    data = _post(client, valid_payload)
    assert len(data["schedules"]) == 3
    for schedule in data["schedules"]:
        assert schedule["light"] == p_late_light(schedule["p_late_weighted"])


def test_recommended_schedule_light_matches_a_green_summary(client, valid_payload):
    data = _post(client, {**valid_payload, "zone": "trujillo_cercado"})
    summary = data["summary"]
    chosen = next(s for s in data["schedules"] if s["kind"] == summary["recommended_schedule"])
    assert chosen["light"] == summary["light"] == "green"


def test_explanation_accepts_the_schedule_with_its_light(client, valid_payload):
    schedule = _post(client, valid_payload)["schedules"][1]
    body = {"business_type": valid_payload["business_type"], "zone": valid_payload["zone"]}
    response = client.post(f"{SCHEDULES}/explanation", json={**body, "schedule": schedule})
    assert response.status_code == 200, response.text
    old = {k: v for k, v in schedule.items() if k != "light"}
    response = client.post(f"{SCHEDULES}/explanation", json={**body, "schedule": old})
    assert response.status_code == 200, response.text


def test_adjust_early_warning_keeps_climate_months():
    warning = EarlyWarning("low", ["2027-01", "2027-02"], 3, "Capital de trabajo a 3 meses.")
    finding = bureau_finding(CreditBureauModel(sbs_rating="deficient"))
    adjusted, reasons = adjust_early_warning(warning, finding, 12)
    assert adjusted is not None
    assert adjusted.level == "high"
    assert adjusted.risk_months == warning.risk_months
    assert adjusted.recommendation.endswith(warning.recommendation)
    assert len(reasons) == 2


# ---------------------------------------------------------------------------------
# Sustento para el comité: cifras sí, descripción libre no
# ---------------------------------------------------------------------------------


def test_committee_report_mentions_event_and_rating_without_description(client, valid_payload):
    body = {
        **valid_payload,
        "expected_events": [{**EVENT, "duration_months": 2, "income_change_percent": -30}],
        "credit_bureau": {"sbs_rating": "cpp", "has_overdue_debts": False},
    }
    text = client.post(COMMITTEE, json=body).json()["text"]
    assert "evento: -30 % de ingresos de julio a agosto de 2027" in text
    assert "calificación SBS CPP" in text
    assert DESCRIPTION not in text


def test_llm_receives_the_event_figures_but_never_the_description(valid_payload):
    llm, messages = fake_llm(text="Sustento del comité.")
    app = create_app(offline_settings())
    app.dependency_overrides[get_llm] = lambda: llm
    body = {
        **valid_payload,
        "expected_events": [EVENT],
        "credit_bureau": {"sbs_rating": "doubtful"},
    }
    with TestClient(app) as c:
        response = c.post(COMMITTEE, json=body)
    assert response.status_code == 200
    sent = messages.sent_text()
    assert "evento: -50 % de ingresos en julio de 2027" in sent
    assert "calificación SBS Dudoso" in sent
    assert DESCRIPTION not in sent
    assert DESCRIPTION not in json.dumps(messages.calls, ensure_ascii=False)


def test_committee_report_changes_with_the_credit_bureau(client, valid_payload):
    """La llave del sustento guardado incluye el récord, que no entra al motor."""
    first = client.post(COMMITTEE, json=valid_payload).json()["text"]
    with_bureau = {**valid_payload, "credit_bureau": {"sbs_rating": "loss"}}
    assert client.post(COMMITTEE, json=with_bureau).json()["text"] != first


def test_events_for_committee_only_keep_months_inside_the_term(valid_payload):
    event = {**EVENT, "start_month": "2027-12", "duration_months": 3}
    request = ScheduleRequest.model_validate({**valid_payload, "expected_events": [event]})
    assert events_for_committee(request) == ["evento: -50 % de ingresos en diciembre de 2027"]


def _schedule(kind, p_late: float, pressure: float) -> Schedule:
    return Schedule(
        kind=kind,
        installments=[("2027-01", 100.0, False)],
        grace_period=None,
        lender_pv=100.0,
        client_total_cost=100.0,
        p_late={},
        p_late_weighted=p_late,
        plan_b=None,
        p_payment_pressure_weighted=pressure,
    )


@pytest.mark.parametrize(
    ("fixed", "seasonal", "expected"),
    [
        # El estacional atrasa más y no baja la presión: se recomienda la cuota fija.
        ((0.33, 0.93), (0.47, 0.92), "fixed"),
        # Diferencia dentro del ruido de la simulación: se queda el estacional.
        ((0.079, 0.81), (0.089, 0.76), "seasonal"),
        # El fijo atrasa menos pero aprieta mucho más mes a mes: se queda el estacional.
        ((0.05, 0.60), (0.10, 0.20), "seasonal"),
        ((0.0, 0.11), (0.0, 0.02), "seasonal"),
    ],
)
def test_recommends_fixed_only_when_it_is_clearly_safer(fixed, seasonal, expected):
    result = ScheduleResult(
        scenarios={},
        enfen_status="alert",
        early_warning=None,
        schedules=[
            _schedule("fixed", *fixed),
            _schedule("seasonal", *seasonal),
            _schedule("seasonal_plan_b", *seasonal),
        ],
        notices=[],
    )
    assert recommended_schedule(result).kind == expected
