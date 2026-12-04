import json
from datetime import date

import pytest

from app.agent.llm import LLMError
from app.agent.profile import (
    INVALID_MESSAGE,
    TIMEOUT_MESSAGE,
    UNAVAILABLE_MESSAGE,
    extract_profile,
)
from app.schemas.credit_bureau import CreditBureauModel
from app.schemas.profile import RequestedLoanModel
from tests.agent.fake_llm import (
    NOTES_CONVERSATION,
    NOTES_EXTRACTION,
    VALID_PROFILE,
    fake_llm,
    server_error,
    timeout_error,
)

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


# --- Préstamo pedido, centrales de riesgo declaradas y giro -------------------------------

CATALOG = {"footwear": "Calzado", "bakery": "Panadería y pastelería", "grocery": "Bodega"}


def _with(**changes: object) -> str:
    return json.dumps({**NOTES_EXTRACTION, **changes})


def test_notes_conversation_fills_profile_loan_bureau_and_business_type():
    llm, _ = fake_llm(output_json=_with())
    result = extract_profile(
        llm, NOTES_CONVERSATION, "Calzado", business_types=CATALOG, selected_business_type=None
    )
    assert result.profile.typical_monthly_income == 4000
    assert result.profile.strong_months == [11, 12, 1, 7]
    assert result.profile.other_household_income == 500
    assert result.profile.other_debt_payments == 300
    assert result.profile.fixed_expenses == 0
    assert result.loan_request == RequestedLoanModel(amount=6000, term_months=12, annual_rate=0.32)
    assert result.credit_bureau == CreditBureauModel(sbs_rating="normal", has_overdue_debts=False)
    assert result.business_type == "bakery"
    assert any("gastos" in n for n in result.advisor_notes)
    assert any("Confírmalo en la central de riesgos" in n for n in result.advisor_notes)


def test_changed_business_type_comes_with_a_note():
    llm, _ = fake_llm(output_json=_with())
    result = extract_profile(
        llm,
        NOTES_CONVERSATION,
        "Calzado",
        business_types=CATALOG,
        selected_business_type="footwear",
    )
    assert result.business_type == "bakery"
    assert any("«Panadería y pastelería»" in n and "«Calzado»" in n for n in result.advisor_notes)


def test_same_business_type_has_no_note():
    llm, _ = fake_llm(output_json=_with())
    result = extract_profile(
        llm, NOTES_CONVERSATION, None, business_types=CATALOG, selected_business_type="bakery"
    )
    assert result.business_type == "bakery"
    assert not any("giro" in n for n in result.advisor_notes)


@pytest.mark.parametrize("business_type", ["panaderia", "otro_giro", ""])
def test_business_type_outside_the_catalog_is_null(business_type):
    llm, _ = fake_llm(output_json=_with(business_type=business_type))
    result = extract_profile(llm, NOTES_CONVERSATION, None, business_types=CATALOG)
    assert result.business_type is None


def test_business_type_without_catalog_is_null():
    llm, _ = fake_llm(output_json=_with())
    assert extract_profile(llm, NOTES_CONVERSATION, None).business_type is None


def test_out_of_range_loan_fields_are_dropped_with_a_note():
    loan = {
        "amount": 2_000_000,
        "term_months": 72,
        "annual_rate": 32,  # en porcentaje y no en decimales: fuera de rango
        "first_payment_month": "2027-13",
    }
    llm, _ = fake_llm(output_json=_with(loan_request=loan))
    result = extract_profile(llm, NOTES_CONVERSATION, None, business_types=CATALOG)
    assert result.loan_request is None
    notes = " ".join(result.advisor_notes)
    for part in ("S/ 2,000,000.00", "72 meses", "3200 %", "2027-13"):
        assert part in notes
    assert result.profile.typical_monthly_income == 4000  # el perfil no se pierde


def test_valid_loan_fields_are_kept_when_others_are_dropped():
    loan = {"amount": 6000, "term_months": 12.5, "annual_rate": 0, "first_payment_month": "2027-03"}
    llm, _ = fake_llm(output_json=_with(loan_request=loan))
    result = extract_profile(llm, NOTES_CONVERSATION, None)
    assert result.loan_request == RequestedLoanModel(amount=6000, first_payment_month="2027-03")
    assert sum("no se llenó" in n for n in result.advisor_notes) == 2


def test_empty_loan_request_is_null():
    empty = {"amount": None, "term_months": None, "annual_rate": None, "first_payment_month": None}
    llm, _ = fake_llm(output_json=_with(loan_request=empty))
    assert extract_profile(llm, NOTES_CONVERSATION, None).loan_request is None


@pytest.mark.parametrize(
    "changes",
    [
        {"loan_request": {"amount": "6k"}},
        {"loan_request": {"amount": 6000, "installment": 600}},
        {"credit_bureau": {"sbs_rating": "moroso", "has_overdue_debts": True}},
        {"credit_bureau": "normal"},
        {"business_type": 3},
    ],
)
def test_unreadable_optional_sections_do_not_break_the_profile(changes):
    llm, _ = fake_llm(output_json=_with(**changes))
    result = extract_profile(llm, NOTES_CONVERSATION, None, business_types=CATALOG)
    assert result.profile.typical_monthly_income == 4000
    (section,) = changes
    assert getattr(result, section) is None
    assert any("no pudo" in n for n in result.advisor_notes)


def test_overdue_debts_are_never_rated_normal():
    bureau = {"sbs_rating": "normal", "has_overdue_debts": True}
    llm, _ = fake_llm(output_json=_with(credit_bureau=bureau))
    result = extract_profile(llm, NOTES_CONVERSATION, None)
    assert result.credit_bureau == CreditBureauModel(sbs_rating="cpp", has_overdue_debts=True)


def test_no_bureau_no_loan_and_no_extra_notes_when_the_llm_returns_null():
    llm, _ = fake_llm()  # VALID_PROFILE: sin préstamo, centrales ni giro
    result = extract_profile(llm, CONVERSATION, None, business_types=CATALOG)
    assert result.loan_request is None
    assert result.credit_bureau is None
    assert result.business_type is None
    assert result.advisor_notes == ["Confirmar con el cuaderno las ventas de agosto."]


def test_notes_conversation_reaches_the_llm_without_the_name_and_with_the_catalog():
    llm, messages = fake_llm(output_json=_with())
    extract_profile(
        llm,
        NOTES_CONVERSATION + ". Steven dice que puede pagar.",
        "Calzado",
        date(2026, 12, 4),
        business_types=CATALOG,
    )
    sent = messages.sent_text()
    assert "steven" not in sent.lower()
    for kept in ("4000", "300", "500", "32%", "6k", "panaderia", "noviembre a enero"):
        assert kept in sent
    assert "- bakery: Panadería y pastelería" in sent
    assert "Año de la conversación: 2026" in sent


def test_prompt_says_the_loan_is_only_copied():
    llm, messages = fake_llm(output_json=_with())
    extract_profile(llm, NOTES_CONVERSATION, None)
    system = messages.calls[0]["system"]
    assert "Solo copias lo que el cliente PIDIÓ" in system
