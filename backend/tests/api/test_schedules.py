from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


def test_returns_three_schedules_in_order(client, valid_payload):
    response = client.post("/api/v1/schedules", json=valid_payload)
    assert response.status_code == 200
    data = response.json()
    assert [c["kind"] for c in data["schedules"]] == ["fixed", "seasonal", "seasonal_plan_b"]
    assert all(len(c["installments"]) == 12 for c in data["schedules"])
    assert data["schedules"][0]["installments"][0]["month"] == "2027-01"
    assert data["compute_time_ms"] < 5000


def test_seasonal_pv_not_below_fixed(client, valid_payload):
    fixed, seasonal, _ = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"]
    assert seasonal["lender_pv"] >= fixed["lender_pv"] - 0.01


def test_notices_that_data_is_demo(client, valid_payload):
    notices = client.post("/api/v1/schedules", json=valid_payload).json()["notices"]
    assert any("demostración" in a for a in notices)


def test_uses_current_enfen_status(client, valid_payload):
    client.put("/api/v1/enfen/status", json={"status": "alert"})
    assert client.post("/api/v1/schedules", json=valid_payload).json()["enfen_status"] == "alert"


def test_business_type_without_data_returns_422(client, valid_payload):
    response = client.post(
        "/api/v1/schedules", json={**valid_payload, "business_type": "inexistente"}
    )
    assert response.status_code == 422
    assert "Giro" in response.json()["detail"]


def test_rejects_malformed_month_and_unknown_fields(client, valid_payload):
    assert (
        client.post(
            "/api/v1/schedules", json={**valid_payload, "start_month": "2027-13"}
        ).status_code
        == 422
    )
    assert client.post("/api/v1/schedules", json={**valid_payload, "amountt": 1}).status_code == 422


def test_rejects_month_both_strong_and_weak(client, valid_payload):
    profile = {**valid_payload["profile"], "strong_months": [1, 6], "weak_months": [6]}
    response = client.post("/api/v1/schedules", json={**valid_payload, "profile": profile})
    assert response.status_code == 422


def test_template_explanation(client, valid_payload):
    seasonal = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"][1]
    response = client.post(
        "/api/v1/schedules/explanation",
        json={"business_type": "footwear", "zone": "el_porvenir", "schedule": seasonal},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["origin"] == "template"
    assert "12 cuotas" in data["text"]


@pytest.mark.parametrize(
    ("index", "name"),
    [(0, "de cuota fija"), (1, "estacional"), (2, "estacional con plan B")],
)
def test_explanation_is_in_spanish_for_every_schedule(client, valid_payload, index, name):
    schedule = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"][index]
    text = client.post(
        "/api/v1/schedules/explanation",
        json={"business_type": "footwear", "zone": "el_porvenir", "schedule": schedule},
    ).json()["text"]
    assert f"cronograma {name} " in text
    assert not any(code in text for code in ("seasonal", "fixed", "plan_b"))


def test_other_debt_payments_reduce_payment_capacity(client, valid_payload):
    base = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"][0]
    valid_payload["profile"]["other_debt_payments"] = 1500
    indebted = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"][0]
    assert indebted["p_late_weighted"] > base["p_late_weighted"]


def test_plan_b_offer_shows_installments_if_accepted(client, valid_payload):
    schedules = client.post("/api/v1/schedules", json=valid_payload).json()["schedules"]
    assert all("recovery_time_months" in s for s in schedules)
    plan_b = schedules[2]["plan_b"]
    if plan_b is not None:  # el motor no lo ofrece si no reduce el atraso
        assert len(plan_b["installments_if_accepted"]) == valid_payload["term_months"]
        assert set(plan_b["activatable_months"]) <= {
            i["month"] for i in plan_b["installments_if_accepted"]
        }


def test_response_says_where_the_business_is_in_its_cycle(client, valid_payload):
    cycle = client.post("/api/v1/schedules", json=valid_payload).json()["cycle"]
    today = datetime.now(tz=ZoneInfo("America/Lima")).strftime("%Y-%m")
    assert cycle["evaluation_month"] == today
    assert len(cycle["months"]) == 12
    assert cycle["months"][0]["month"] == today
    assert cycle["months"][0]["relative_to_evaluation"] == 1.0
    assert cycle["current_phase"] == cycle["months"][0]["phase"]
    assert cycle["current_phase"] in {"rising", "peak", "falling", "valley", "flat"}


@pytest.mark.parametrize("chosen", ["fixed", "seasonal", "seasonal_plan_b"])
def test_committee_report_for_each_schedule(client, valid_payload, chosen):
    response = client.post(
        "/api/v1/schedules/committee-report", json={**valid_payload, "chosen_schedule": chosen}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["origin"] == "template"  # los tests no tienen LLM
    assert body["chosen_schedule"] == chosen
    assert "Frente a la cuota fija" in body["text"]
    assert len(body["capacity"]) == valid_payload["term_months"]
    assert body["cycle"]["evaluation_month"] == datetime.now(tz=ZoneInfo("America/Lima")).strftime(
        "%Y-%m"
    )
    assert body["sources"]


def test_committee_report_defaults_to_seasonal(client, valid_payload):
    body = client.post("/api/v1/schedules/committee-report", json=valid_payload).json()
    assert body["chosen_schedule"] == "seasonal"


def test_committee_report_rejects_unknown_zone(client, valid_payload):
    response = client.post(
        "/api/v1/schedules/committee-report", json={**valid_payload, "zone": "atlantida"}
    )
    assert response.status_code == 422


def _installments(client, payload):
    response = client.post("/api/v1/schedules", json=payload)
    assert response.status_code == 200, response.text
    return [[i["amount"] for i in c["installments"]] for c in response.json()["schedules"]]


def test_evaluation_month_changes_the_installments(client, valid_payload):
    base = _installments(client, valid_payload)
    # Enero es un mes fuerte: el mismo ingreso, evaluado en un mes fuerte, vale más.
    valid_payload["profile"] = {**valid_payload["profile"], "evaluation_month": 1}
    strong = _installments(client, valid_payload)
    valid_payload["profile"] = {**valid_payload["profile"], "evaluation_month": 6}
    weak = _installments(client, valid_payload)
    assert strong != base
    assert weak != strong


def test_evaluation_month_in_a_no_income_month_returns_422(client, valid_payload):
    valid_payload["profile"] = {
        **valid_payload["profile"],
        "no_income_months": [4, 5],
        "evaluation_month": 4,
    }
    assert client.post("/api/v1/schedules", json=valid_payload).status_code == 422
    assert client.post("/api/v1/schedules/committee-report", json=valid_payload).status_code == 422


def test_committee_report_says_the_evaluated_month(client, valid_payload):
    valid_payload["profile"] = {**valid_payload["profile"], "evaluation_month": 11}
    report = client.post("/api/v1/schedules/committee-report", json=valid_payload).json()
    assert "evaluado en noviembre" in report["text"]


def test_cycle_starts_at_the_evaluation_month(client, valid_payload):
    valid_payload["profile"] = {**valid_payload["profile"], "evaluation_month": 3}
    cycle = client.post("/api/v1/schedules", json=valid_payload).json()["cycle"]
    assert cycle["evaluation_month"].endswith("-03")
    assert cycle["months"][0]["relative_to_evaluation"] == 1.0
