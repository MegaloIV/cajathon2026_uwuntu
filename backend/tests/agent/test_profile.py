import json

import pytest

from app.agent.llm import LLMError
from app.agent.profile import (
    INVALID_MESSAGE,
    TIMEOUT_MESSAGE,
    UNAVAILABLE_MESSAGE,
    extract_profile,
)
from tests.agent.fake_llm import VALID_PROFILE, fake_llm, server_error, timeout_error

CONVERSATION = (
    "Asesor: ¿Cómo se llama?\nCliente: Me llamo Rosa Quispe, DNI 45678912, RUC 20123456789. "
    "Vendo unos 5000 al mes; en julio, agosto y septiembre vendo más."
)


def test_valid_profile_is_returned():
    llm, _ = fake_llm()
    extraction = extract_profile(llm, CONVERSATION, "Cultivo de palta")
    assert extraction.profile.strong_months == [7, 8, 9]
    assert extraction.profile.no_income_months == [1, 2]
    assert extraction.profile.other_household_income == 900
    assert extraction.profile.other_debt_payments == 300
    assert extraction.advisor_notes == ["Confirmar con el cuaderno las ventas de agosto."]


def test_request_uses_configured_model_low_effort_and_structured_output():
    llm, messages = fake_llm()
    extract_profile(llm, CONVERSATION, None)
    call = messages.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["output_config"] == {"effort": "low"}
    assert call["output_format"].__name__ == "ProfileExtraction"


def test_text_sent_to_llm_has_no_names_or_documents():
    llm, messages = fake_llm()
    extract_profile(llm, CONVERSATION, "Cultivo de palta")
    sent = messages.sent_text()
    for secret in ("45678912", "20123456789", "Rosa", "Quispe"):
        assert secret not in sent
    assert "Cultivo de palta" in sent
    assert "5000" in sent


def test_prompt_never_asks_the_llm_for_the_installment():
    llm, messages = fake_llm()
    extract_profile(llm, CONVERSATION, None)
    assert "No decides ni sugieres el monto, el plazo ni la cuota" in messages.calls[0]["system"]


@pytest.mark.parametrize(
    "profile_change",
    [
        {"strong_months": [3], "weak_months": [3]},  # mes fuerte y flojo a la vez
        {"strong_months": [13]},
        {"fixed_expenses": -100},
    ],
)
def test_invalid_llm_output_raises_llm_error(profile_change):
    output = {**VALID_PROFILE, "profile": {**VALID_PROFILE["profile"], **profile_change}}
    llm, _ = fake_llm(output_json=json.dumps(output))
    with pytest.raises(LLMError, match="no pudo armar un perfil válido"):
        extract_profile(llm, CONVERSATION, None)


def test_truncated_json_raises_llm_error():
    llm, _ = fake_llm(output_json='{"profile": {"strong_months": [7')
    with pytest.raises(LLMError) as e:
        extract_profile(llm, CONVERSATION, None)
    assert str(e.value) == INVALID_MESSAGE


def test_refusal_raises_llm_error():
    llm, _ = fake_llm(stop_reason="refusal")
    with pytest.raises(LLMError):
        extract_profile(llm, CONVERSATION, None)


@pytest.mark.parametrize(
    ("error", "message"),
    [(timeout_error(), TIMEOUT_MESSAGE), (server_error(), UNAVAILABLE_MESSAGE)],
)
def test_sdk_errors_raise_llm_error_in_spanish(error, message):
    llm, _ = fake_llm(error=error)
    with pytest.raises(LLMError) as e:
        extract_profile(llm, CONVERSATION, None)
    assert str(e.value) == message


def test_advisor_notes_are_trimmed_and_capped():
    output = {**VALID_PROFILE, "advisor_notes": ["  a  ", "", "b", "c", "d", "e", "f"]}
    llm, _ = fake_llm(output_json=json.dumps(output))
    assert extract_profile(llm, CONVERSATION, None).advisor_notes == ["a", "b", "c", "d", "e"]


@pytest.mark.parametrize("income", [0, None])
def test_unknown_income_asks_the_advisor_for_it(income):
    unknown_income = json.loads(json.dumps(VALID_PROFILE))
    unknown_income["profile"]["typical_monthly_income"] = income
    llm, _ = fake_llm(output_json=json.dumps(unknown_income))
    with pytest.raises(LLMError, match="no dice cuánto vende"):
        extract_profile(llm, "Vendo zapatos en El Porvenir desde hace años.", None)
