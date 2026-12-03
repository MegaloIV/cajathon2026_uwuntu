import pytest


@pytest.fixture
def payload() -> dict[str, object]:
    return {
        "outstanding_principal": 8000,
        "total_debt": 9000,
        "annual_rate": 0.35,
        "affordable_installment": 500,
        "refinance_term_months": 24,
        "start_month": "2027-03",
        "grace_months": 2,
        "grace_kind": "partial",
    }


def test_compares_reschedule_and_refinance(client, payload):
    response = client.post("/api/v1/restructuring/simulation", json=payload)
    assert response.status_code == 200
    reschedule, refinance = response.json()["options"]
    assert (reschedule["kind"], refinance["kind"]) == ("reschedule", "refinance")
    assert reschedule["regular_installment"] == 500
    assert refinance["term_months"] == 24
    assert refinance["grace_period"] == {"kind": "partial", "months": ["2027-03", "2027-04"]}
    assert all(i["interest_only"] for i in refinance["installments"][:2])
    for option in (reschedule, refinance):
        assert any("sobreendeudamiento" in n for n in option["notices"])
        assert any("acepta" in n for n in option["notices"])


def test_without_payment_capacity_only_refinance(client, payload):
    payload["affordable_installment"] = 0
    options = client.post("/api/v1/restructuring/simulation", json=payload).json()["options"]
    assert [o["kind"] for o in options] == ["refinance"]
    assert any("Reprogramación no disponible" in n for n in options[0]["notices"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("total_debt", 5000),  # menor que el saldo de capital
        ("grace_months", 4),  # el experto: hasta 3 meses
        ("refinance_term_months", 2),  # no queda un mes de pago tras la gracia
        ("grace_kind", "total"),  # los valores van en inglés: full o partial
    ],
)
def test_invalid_requests_return_422(client, payload, field, value):
    payload[field] = value
    assert client.post("/api/v1/restructuring/simulation", json=payload).status_code == 422
