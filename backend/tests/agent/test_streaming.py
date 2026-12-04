"""Texto del LLM a trozos (SSE de Chat Completions y SDK de Claude), con plantilla de respaldo."""

import json
from collections.abc import Callable

import httpx
import pytest

from app.agent.explanation import stream_text
from app.agent.llm import LLM, LLMError, LLMTimeoutError, LLMUnavailableError, compat_stream
from app.agent.streaming import (
    TextDelta,
    TextDone,
    TextEvent,
    TextReplace,
    stream_or_template,
)
from tests.agent.fake_llm import fake_llm, server_error, timeout_error

AUTOMATIC = "Si llega el Niño, el plan B se activa automáticamente y pagas menos."


def sse_body(*chunks: str, finish_reason: str | None = "stop", done: bool = True) -> bytes:
    """Cuerpo SSE como el de Devlum: un `data:` por trozo y el cierre `[DONE]`."""
    lines = [": keep-alive"]
    for chunk in chunks:
        delta = {"choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}]}
        lines.append(f"data: {json.dumps(delta)}")
    if finish_reason is not None:
        end = {"choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]}
        lines.append(f"data: {json.dumps(end)}")
    if done:
        lines.append("data: [DONE]")
    return ("\n\n".join(lines) + "\n\n").encode()


def sse_response(*chunks: str, **kwargs: object) -> httpx.Response:
    return httpx.Response(
        200,
        content=sse_body(*chunks, **kwargs),  # pyright: ignore[reportArgumentType]
        headers={"content-type": "text/event-stream"},
    )


def compat_llm(handler: Callable[[httpx.Request], httpx.Response]) -> LLM:
    client = httpx.Client(base_url="https://llm.test/v1", transport=httpx.MockTransport(handler))
    return LLM(client=None, model="claude-sonnet-5-5", compat=client)


def _events(llm: LLM | None, rejects: Callable[[str], bool] = lambda _t: False) -> list[TextEvent]:
    return list(stream_or_template(llm, "sistema", "mensaje", "Plantilla.", rejects, "Prueba"))


# ---------------------------------------------------------------------------------
# Proveedor compatible con OpenAI
# ---------------------------------------------------------------------------------


def test_compat_stream_sends_stream_true_and_yields_each_chunk():
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        seen.append(json.loads(request.content))
        return sse_response("Pagarás ", "12 cuotas", ".")

    chunks = list(compat_stream(compat_llm(handler), "sistema", "hola", 500))
    assert chunks == ["Pagarás ", "12 cuotas", "."]
    assert seen[0]["stream"] is True
    assert seen[0]["model"] == "claude-sonnet-5-5"
    assert seen[0]["max_tokens"] == 500


def test_compat_stream_joins_content_parts():
    body = {"choices": [{"delta": {"content": [{"type": "text", "text": "Uno."}]}}]}
    content = f"data: {json.dumps(body)}\n\ndata: [DONE]\n\n".encode()
    llm = compat_llm(lambda _r: httpx.Response(200, content=content))
    assert list(compat_stream(llm, "s", "u", 100)) == ["Uno."]


def test_compat_stream_accepts_finish_reason_without_done():
    llm = compat_llm(lambda _r: sse_response("Hola.", done=False))
    assert list(compat_stream(llm, "s", "u", 100)) == ["Hola."]


@pytest.mark.parametrize(
    ("handler", "error"),
    [
        (lambda _r: httpx.Response(401, json={"error": {"message": "clave"}}), LLMUnavailableError),
        (lambda _r: httpx.Response(502), LLMUnavailableError),
        (lambda _r: sse_response("Corto", finish_reason="length"), LLMError),
        (lambda _r: sse_response("Cortado", finish_reason=None, done=False), LLMError),
        (lambda _r: httpx.Response(200, content=b"data: no es json\n\n"), LLMError),
        (
            lambda _r: httpx.Response(200, content=b'data: {"error": {"message": "x"}}\n\n'),
            LLMUnavailableError,
        ),
    ],
)
def test_compat_stream_failures_raise_llm_error(handler, error):
    with pytest.raises(error):
        list(compat_stream(compat_llm(handler), "s", "u", 100))


def test_compat_stream_timeout_is_its_own_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=request)

    with pytest.raises(LLMTimeoutError):
        list(compat_stream(compat_llm(handler), "s", "u", 100))


# ---------------------------------------------------------------------------------
# SDK de Claude
# ---------------------------------------------------------------------------------


def test_anthropic_stream_uses_the_same_params_as_complete_text():
    llm, messages = fake_llm(text="Pagarás 12 cuotas.")
    assert "".join(stream_text(llm, "sistema", "hola")) == "Pagarás 12 cuotas."
    call = messages.calls[-1]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["system"] == "sistema"
    assert call["output_config"] == {"effort": "low"}
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert call["fallbacks"] == "default"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"error": timeout_error()},
        {"error": server_error()},
        {"stream_error": server_error()},
        {"stop_reason": "max_tokens"},
        {"stop_reason": "refusal"},
    ],
)
def test_anthropic_stream_failures_raise_llm_error(kwargs):
    llm, _ = fake_llm(text="Pagarás 12 cuotas.", **kwargs)
    with pytest.raises(LLMError):
        list(stream_text(llm, "s", "u"))


# ---------------------------------------------------------------------------------
# Eventos con respaldo
# ---------------------------------------------------------------------------------


def test_without_llm_the_template_replaces_at_once():
    assert _events(None) == [TextReplace("Plantilla."), TextDone("Plantilla.", "template")]


def test_llm_text_arrives_in_deltas_and_ends_with_the_full_text():
    events = _events(compat_llm(lambda _r: sse_response(" Pagarás ", "12 cuotas. ")))
    assert events == [
        TextDelta(" Pagarás "),
        TextDelta("12 cuotas. "),
        TextDone("Pagarás 12 cuotas.", "llm"),
    ]


def test_rejected_text_is_replaced_by_the_template_at_the_end():
    llm = compat_llm(lambda _r: sse_response(AUTOMATIC))
    events = _events(llm, rejects=lambda t: "automáticamente" in t)
    assert events == [
        TextDelta(AUTOMATIC),
        TextReplace("Plantilla."),
        TextDone("Plantilla.", "template"),
    ]


@pytest.mark.parametrize(
    "handler",
    [
        lambda _r: httpx.Response(500),
        lambda _r: sse_response("A medias", finish_reason="length"),
        lambda _r: sse_response("   "),
    ],
)
def test_llm_failure_ends_with_the_template(handler):
    events = _events(compat_llm(handler))
    assert events[-2:] == [TextReplace("Plantilla."), TextDone("Plantilla.", "template")]


def test_failure_in_the_middle_keeps_the_partial_until_replaced():
    llm, _ = fake_llm(text="Pagarás doce cuotas.", stream_error=timeout_error())
    events = _events(llm)
    assert events == [
        TextDelta("Pagarás "),
        TextReplace("Plantilla."),
        TextDone("Plantilla.", "template"),
    ]
