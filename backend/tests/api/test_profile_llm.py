"""POST /profile y POST /schedules/explanation con el LLM simulado (nunca la API real)."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent.deps import get_llm
from app.agent.llm import LLM
from app.config import Settings
from app.main import create_app
from tests.agent.fake_llm import (
    NOTES_CONVERSATION,
    NOTES_EXTRACTION,
    VALID_PROFILE,
    fake_llm,
    server_error,
    timeout_error,
)
from tests.api.conftest import offline_settings

CONVERSATION = (
    "Asesor: Buenos días, señora Rosa Quispe.\n"
    "Rosa: Mi DNI es 45678912 y mi RUC 10456789123. Vendo palta, unos 5000 al mes; "
    "gasto 3000 entre la chacra y la casa. Mi esposo gana 900. Pago 300 a otra caja."
)

SCHEDULE = {
    "kind": "seasonal",
    "installments": [
        {"month": "2027-01", "amount": 900.0, "interest_only": False},
        {"month": "2027-02", "amount": 1500.0, "interest_only": False},
    ],
    "grace_period": None,
    "lender_pv": 2300.0,
    "client_total_cost": 2400.0,
    "p_late": {"normal": 0.04, "heavy_rains": 0.1, "strong_nino": 0.2, "extreme_nino": 0.3},
    "p_late_weighted": 0.15,
    "plan_b": None,
    "recovery_time_months": 1,
}


def _client_with(llm: LLM) -> TestClient:
    app = create_app(offline_settings())
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def _post_profile(client: TestClient) -> tuple[int, dict]:
    response = client.post(
        "/api/v1/profile", json={"conversation": CONVERSATION, "business_type": "footwear"}
    )
    return response.status_code, response.json()


def test_profile_without_llm_is_demo(client):
    status, data = _post_profile(client)
    assert status == 200
    assert data["origin"] == "demo"
    assert data["notices"]


def test_profile_with_llm_is_validated():
    llm, messages = fake_llm()
    with _client_with(llm) as c:
        status, data = _post_profile(c)
    assert status == 200
    assert data["origin"] == "llm"
    assert data["profile"] == {**VALID_PROFILE["profile"], "evaluation_month": None}
    assert "Confirmar con el cuaderno las ventas de agosto." in data["notices"]
    assert len(messages.calls) == 1


def test_profile_sends_business_type_name_and_no_documents():
    llm, messages = fake_llm()
    with _client_with(llm) as c:
        _post_profile(c)
    sent = messages.sent_text()
    for secret in ("45678912", "10456789123", "Rosa", "Quispe"):
        assert secret not in sent
    assert "Giro del negocio" in sent


@pytest.mark.parametrize(
    "kwargs",
    [
        {"output_json": json.dumps({**VALID_PROFILE, "profile": {"fixed_expenses": 100}})},
        {"output_json": "no es JSON"},
        {"stop_reason": "refusal"},
        {"error": server_error()},
    ],
)
def test_profile_llm_failure_is_503_in_spanish(kwargs):
    llm, _ = fake_llm(**kwargs)
    with _client_with(llm) as c:
        status, data = _post_profile(c)
    assert status == 503
    assert "Completa el perfil con el formulario" in data["detail"]


def test_profile_llm_timeout_is_503():
    llm, _ = fake_llm(error=timeout_error())
    with _client_with(llm) as c:
        status, data = _post_profile(c)
    assert status == 503
    assert "tardó demasiado" in data["detail"]


def _settings_with_key(offline_mode: bool) -> Settings:
    """Settings sin .env y con una clave falsa: el cliente se crea, pero nunca se llama."""
    return offline_settings().model_copy(
        update={"offline_mode": offline_mode, "llm_api_key": SecretStr("clave-falsa")}
    )


def test_lifespan_creates_llm_client_only_with_key_and_online():
    app = create_app(_settings_with_key(offline_mode=False))
    with TestClient(app):
        llm = app.state.llm
        assert isinstance(llm, LLM)
        assert llm.model == "claude-haiku-5-5"
    app = create_app(_settings_with_key(offline_mode=True))
    with TestClient(app):
        assert app.state.llm is None


def _post_explanation(client: TestClient) -> tuple[int, dict]:
    response = client.post(
        "/api/v1/schedules/explanation",
        json={"business_type": "footwear", "zone": "el_porvenir", "schedule": SCHEDULE},
    )
    return response.status_code, response.json()


def test_explanation_without_llm_is_template(client):
    status, data = _post_explanation(client)
    assert status == 200
    assert data["origin"] == "template"
    assert "2 cuotas" in data["text"]


def test_explanation_with_llm():
    llm, _ = fake_llm(text="Pagarás 2 cuotas: S/ 900.00 en enero y S/ 1,500.00 en febrero.")
    with _client_with(llm) as c:
        status, data = _post_explanation(c)
    assert status == 200
    assert data == {
        "text": "Pagarás 2 cuotas: S/ 900.00 en enero y S/ 1,500.00 en febrero.",
        "origin": "llm",
    }


@pytest.mark.parametrize("error", [timeout_error(), server_error()])
def test_explanation_llm_failure_is_template_never_error(error):
    llm, _ = fake_llm(error=error)
    with _client_with(llm) as c:
        status, data = _post_explanation(c)
    assert status == 200
    assert data["origin"] == "template"


def test_profile_returns_requested_loan_bureau_and_catalog_business_type():
    output = {**NOTES_EXTRACTION, "business_type": "seasonal_retail"}
    llm, messages = fake_llm(output_json=json.dumps(output))
    with _client_with(llm) as c:
        response = c.post(
            "/api/v1/profile",
            json={"conversation": NOTES_CONVERSATION, "business_type": "footwear"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["loan_request"] == {
        "amount": 6000.0,
        "term_months": 12,
        "annual_rate": 0.32,
        "first_payment_month": None,
    }
    assert data["credit_bureau"] == {"sbs_rating": "normal", "has_overdue_debts": False}
    assert data["business_type"] == "seasonal_retail"
    assert data["notices"][0].startswith("Perfil extraído por el asistente")
    assert any("se cambió el giro" in n for n in data["notices"])
    sent = messages.sent_text()
    assert "steven" not in sent.lower()
    assert "- footwear: Fabricación de calzado" in sent


def test_profile_drops_unknown_business_type_and_out_of_range_loan():
    output = {
        **NOTES_EXTRACTION,
        "business_type": "bakery",  # no está en el catálogo de demostración
        "loan_request": {"amount": 6000, "term_months": 99},
    }
    llm, _ = fake_llm(output_json=json.dumps(output))
    with _client_with(llm) as c:
        status, data = _post_profile(c)
    assert status == 200
    assert data["business_type"] is None
    assert data["loan_request"]["amount"] == 6000
    assert data["loan_request"]["term_months"] is None
    assert any("99 meses" in n for n in data["notices"])


def test_demo_profile_has_no_loan_bureau_or_business_type(client):
    _, data = _post_profile(client)
    assert data["loan_request"] is None
    assert data["credit_bureau"] is None
    assert data["business_type"] is None
