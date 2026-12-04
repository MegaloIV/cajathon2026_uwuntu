"""Proveedor compatible con OpenAI Chat Completions (p. ej. Devlum): sin llamar a internet."""

import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from app.agent.explanation import complete_text
from app.agent.llm import (
    DEFAULT_OPENAI_BASE_URL,
    LLM,
    LLMError,
    LLMTimeoutError,
    LLMUnavailableError,
    compat_complete,
    create_llm,
    provider_for,
)
from app.agent.profile import extract_profile
from app.config import Settings
from tests.agent.fake_llm import NOTES_CONVERSATION, NOTES_EXTRACTION, VALID_PROFILE


def _settings(**kwargs) -> Settings:
    return Settings(_env_file=None, database_url=None, **kwargs)  # pyright: ignore[reportCallIssue]


def _llm(handler: Callable[[httpx.Request], httpx.Response]) -> LLM:
    client = httpx.Client(base_url="https://llm.test/v1", transport=httpx.MockTransport(handler))
    return LLM(client=None, model="claude-sonnet-5-5", compat=client)


def _answer(content: object, finish_reason: str = "stop") -> httpx.Response:
    choice = {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
    return httpx.Response(200, json={"choices": [choice]})


@pytest.mark.parametrize(
    ("key", "kwargs", "expected"),
    [
        ("sk-ant-abc", {}, "anthropic"),
        ("sk-dl-abc", {}, "openai"),
        ("otra-clave", {"llm_base_url": "https://otro.proveedor/v1"}, "openai"),
        ("otra-clave", {}, "anthropic"),
        ("sk-ant-abc", {"llm_provider": "openai"}, "openai"),
        ("sk-dl-abc", {"llm_provider": "anthropic"}, "anthropic"),
    ],
)
def test_provider_follows_the_key_unless_fixed(key, kwargs, expected):
    assert provider_for(_settings(**kwargs), key) == expected


def test_devlum_key_creates_compat_client_with_bearer_and_default_url():
    llm = create_llm(_settings(llm_api_key=SecretStr("sk-dl-prueba")))
    assert llm is not None
    try:
        assert llm.provider == "openai"
        assert llm.client is None
        assert llm.compat is not None
        assert str(llm.compat.base_url).rstrip("/") == DEFAULT_OPENAI_BASE_URL
        assert llm.compat.headers["Authorization"] == "Bearer sk-dl-prueba"
    finally:
        llm.close()


def test_chat_completion_sends_system_user_and_model():
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        seen.append(json.loads(request.content))
        return _answer("  Pagarás 12 cuotas.  ")

    assert compat_complete(_llm(handler), "sistema", "hola", 500) == "Pagarás 12 cuotas."
    body = seen[0]
    assert body["model"] == "claude-sonnet-5-5"
    assert body["max_tokens"] == 500
    assert body["messages"] == [
        {"role": "system", "content": "sistema"},
        {"role": "user", "content": "hola"},
    ]


def test_content_as_list_of_parts_is_joined():
    llm = _llm(
        lambda _r: _answer([{"type": "text", "text": "Uno."}, {"type": "text", "text": "Dos."}])
    )
    assert compat_complete(llm, "s", "u", 100) == "Uno. Dos."


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (lambda _r: httpx.Response(401, json={"error": {"message": "clave"}}), LLMUnavailableError),
        (lambda _r: httpx.Response(402, json={"error": {"message": "saldo"}}), LLMUnavailableError),
        (lambda _r: httpx.Response(502), LLMUnavailableError),
        (lambda _r: _answer("corto", finish_reason="length"), LLMError),
        (lambda _r: _answer(""), LLMError),
        (lambda _r: httpx.Response(200, json={"sin": "choices"}), LLMError),
        (lambda _r: httpx.Response(200, text="no es json"), LLMError),
    ],
)
def test_failures_raise_llm_error(handler, error):
    with pytest.raises(error):
        compat_complete(_llm(handler), "s", "u", 100)


def test_timeout_is_its_own_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=request)

    with pytest.raises(LLMTimeoutError):
        compat_complete(_llm(handler), "s", "u", 100)


def test_explanation_and_committee_use_the_compat_provider():
    assert complete_text(_llm(lambda _r: _answer("Texto.")), "s", "u") == "Texto."


def test_profile_is_parsed_even_inside_a_code_block():
    fenced = "```json\n" + json.dumps(VALID_PROFILE) + "\n```"
    extraction = extract_profile(_llm(lambda _r: _answer(fenced)), "conversación", None)
    assert extraction.profile.typical_monthly_income == 5000
    assert extraction.advisor_notes == ["Confirmar con el cuaderno las ventas de agosto."]


def test_profile_schema_goes_in_the_system_prompt():
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return _answer(json.dumps(VALID_PROFILE))

    extract_profile(_llm(handler), "conversación", None)
    system = seen[0]["messages"][0]["content"]  # pyright: ignore[reportIndexIssue]
    assert "typical_monthly_income" in system


@pytest.mark.parametrize(
    ("handler", "message_part"),
    [
        (lambda _r: _answer("no hay perfil aquí"), "perfil"),
        (lambda _r: httpx.Response(500), ""),
    ],
)
def test_profile_failures_become_advisor_messages(handler, message_part):
    with pytest.raises(LLMError) as info:
        extract_profile(_llm(handler), "conversación", None)
    assert message_part in str(info.value)


def test_notes_conversation_with_the_compat_provider_fills_everything():
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return _answer(json.dumps(NOTES_EXTRACTION))

    result = extract_profile(
        _llm(handler),
        NOTES_CONVERSATION,
        "Calzado",
        business_types={"footwear": "Calzado", "bakery": "Panadería y pastelería"},
        selected_business_type="footwear",
    )
    assert result.loan_request is not None
    assert (result.loan_request.amount, result.loan_request.term_months) == (6000, 12)
    assert result.loan_request.annual_rate == 0.32
    assert result.credit_bureau is not None
    assert result.credit_bureau.sbs_rating == "normal"
    assert result.business_type == "bakery"
    assert any("se cambió el giro" in n for n in result.advisor_notes)
    system = seen[0]["messages"][0]["content"]  # pyright: ignore[reportIndexIssue]
    assert "loan_request" in system
    assert '"unreadable"' not in system  # el campo interno no va en el esquema


def test_compat_loan_out_of_range_is_dropped_without_losing_the_profile():
    output = {**NOTES_EXTRACTION, "loan_request": {"amount": -5, "term_months": 120}}
    result = extract_profile(_llm(lambda _r: _answer(json.dumps(output))), "conversación", None)
    assert result.loan_request is None
    assert result.profile.typical_monthly_income == 4000
    assert sum("no se llenó" in n for n in result.advisor_notes) == 2
