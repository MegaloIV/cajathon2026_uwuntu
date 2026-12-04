"""POST /schedules/explanation/stream y /schedules/committee-report/stream (SSE), sin internet."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.agent.deps import get_llm
from app.agent.llm import LLM
from app.main import create_app
from tests.agent.test_streaming import AUTOMATIC, compat_llm, sse_response
from tests.api.conftest import offline_settings
from tests.api.test_auth import ANALYST, _authenticator, _settings, bearer

EXPLANATION = "/api/v1/schedules/explanation/stream"
COMMITTEE = "/api/v1/schedules/committee-report/stream"
REPORT_TEXT = ("El cliente ", "tiene un negocio de calzado ", "con ventas en verano.")


def events(response: httpx2.Response) -> list[tuple[str, Any]]:
    """Los eventos SSE de la respuesta, con su `data` ya leído como JSON."""
    assert response.headers["content-type"].startswith("text/event-stream")
    parsed = []
    for block in response.text.split("\n\n"):
        if not block.strip():
            continue
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        parsed.append((fields["event"], json.loads(fields["data"])))
    return parsed


class CountingLLM:
    """LLM compatible con OpenAI que cuenta las llamadas y responde con SSE."""

    def __init__(self, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.calls = 0

        def counted(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return handler(request)

        self.llm = compat_llm(counted)


def _client_with(llm: LLM | None) -> TestClient:
    app = create_app(offline_settings())
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


@pytest.fixture
def seasonal(client, valid_payload) -> dict[str, Any]:
    return client.post("/api/v1/schedules", json=valid_payload).json()["schedules"][2]


def _explanation_body(schedule: dict[str, Any]) -> dict[str, Any]:
    return {"business_type": "footwear", "zone": "el_porvenir", "schedule": schedule}


# ---------------------------------------------------------------------------------
# Explicación para el cliente
# ---------------------------------------------------------------------------------


def test_explanation_stream_without_llm_sends_the_template(client, seasonal):
    template = client.post("/api/v1/schedules/explanation", json=_explanation_body(seasonal))
    response = client.post(EXPLANATION, json=_explanation_body(seasonal))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    text = template.json()["text"]
    assert events(response) == [
        ("replace", {"text": text}),
        ("done", {"text": text, "origin": "template"}),
    ]


def test_explanation_stream_sends_each_chunk_and_the_full_text(seasonal):
    fake = CountingLLM(lambda _r: sse_response("Pagarás ", "12 cuotas."))
    with _client_with(fake.llm) as c:
        response = c.post(EXPLANATION, json=_explanation_body(seasonal))
    assert events(response) == [
        ("delta", {"text": "Pagarás "}),
        ("delta", {"text": "12 cuotas."}),
        ("done", {"text": "Pagarás 12 cuotas.", "origin": "llm"}),
    ]


def test_explanation_stream_replaces_automatic_plan_b_with_the_template(client, seasonal):
    template = client.post("/api/v1/schedules/explanation", json=_explanation_body(seasonal))
    with _client_with(compat_llm(lambda _r: sse_response(AUTOMATIC))) as c:
        response = c.post(EXPLANATION, json=_explanation_body(seasonal))
    text = template.json()["text"]
    assert events(response) == [
        ("delta", {"text": AUTOMATIC}),
        ("replace", {"text": text}),
        ("done", {"text": text, "origin": "template"}),
    ]


def test_explanation_stream_falls_back_when_the_llm_fails(seasonal):
    with _client_with(compat_llm(lambda _r: httpx.Response(503))) as c:
        kinds = [kind for kind, _ in events(c.post(EXPLANATION, json=_explanation_body(seasonal)))]
    assert kinds == ["replace", "done"]


def test_explanation_stream_rejects_invalid_schedule_before_streaming(client, seasonal):
    response = client.post(EXPLANATION, json=_explanation_body({**seasonal, "installments": []}))
    assert response.status_code == 422


# ---------------------------------------------------------------------------------
# Sustento para el comité
# ---------------------------------------------------------------------------------


def test_committee_stream_sends_facts_first_and_matches_the_plain_endpoint(client, valid_payload):
    streamed = events(client.post(COMMITTEE, json=valid_payload))
    plain = client.post("/api/v1/schedules/committee-report", json=valid_payload).json()
    assert [kind for kind, _ in streamed] == ["facts", "replace", "done"]
    facts = streamed[0][1]
    assert facts == {k: v for k, v in plain.items() if k not in ("text", "origin")}
    assert streamed[-1][1] == {"text": plain["text"], "origin": "template"}


def test_committee_stream_writes_with_the_llm_and_fills_the_cache(valid_payload):
    fake = CountingLLM(lambda _r: sse_response(*REPORT_TEXT))
    full = "".join(REPORT_TEXT)
    with _client_with(fake.llm) as c:
        first = events(c.post(COMMITTEE, json=valid_payload))
        second = events(c.post(COMMITTEE, json=valid_payload))
        plain = c.post("/api/v1/schedules/committee-report", json=valid_payload).json()
    assert [kind for kind, _ in first] == ["facts", "delta", "delta", "delta", "done"]
    assert first[-1][1] == {"text": full, "origin": "llm"}
    # La segunda vez sale de la caché: el texto en un solo trozo, sin volver a llamar al LLM.
    assert second == [
        first[0],
        ("delta", {"text": full}),
        ("done", {"text": full, "origin": "llm"}),
    ]
    assert plain["text"] == full
    assert plain["origin"] == "llm"
    assert fake.calls == 1


def test_committee_stream_uses_the_cache_of_the_plain_endpoint(valid_payload):
    fake = CountingLLM(lambda _r: sse_response("Sustento listo."))
    body = {"choices": [{"message": {"content": "Sustento guardado."}, "finish_reason": "stop"}]}
    plain_llm = CountingLLM(lambda _r: httpx.Response(200, json=body))
    app = create_app(offline_settings())
    current: list[LLM] = [plain_llm.llm]
    app.dependency_overrides[get_llm] = lambda: current[0]
    with TestClient(app) as c:
        c.post("/api/v1/schedules/committee-report", json=valid_payload)
        current[0] = fake.llm
        streamed = events(c.post(COMMITTEE, json=valid_payload))
    assert streamed[-1][1] == {"text": "Sustento guardado.", "origin": "llm"}
    assert fake.calls == 0


def test_committee_stream_replaces_automatic_plan_b_and_does_not_cache_it(valid_payload):
    fake = CountingLLM(lambda _r: sse_response(AUTOMATIC))
    with _client_with(fake.llm) as c:
        first = events(c.post(COMMITTEE, json=valid_payload))
        events(c.post(COMMITTEE, json=valid_payload))
    assert [kind for kind, _ in first] == ["facts", "delta", "replace", "done"]
    assert first[-1][1]["origin"] == "template"
    assert "automáticamente" not in first[-1][1]["text"]
    assert fake.calls == 2  # la plantilla por una falla no se guarda


def test_committee_stream_falls_back_when_the_llm_cuts_the_text(valid_payload):
    fake = CountingLLM(lambda _r: sse_response("El cliente", finish_reason="length"))
    with _client_with(fake.llm) as c:
        streamed = events(c.post(COMMITTEE, json=valid_payload))
    assert [kind for kind, _ in streamed] == ["facts", "delta", "replace", "done"]
    assert streamed[-1][1]["origin"] == "template"


def test_committee_stream_rejects_unknown_zone_before_streaming(client, valid_payload):
    response = client.post(COMMITTEE, json={**valid_payload, "zone": "atlantida"})
    assert response.status_code == 422


# ---------------------------------------------------------------------------------
# Sesión: las mismas reglas que los endpoints sin streaming
# ---------------------------------------------------------------------------------


@pytest.fixture
def auth_client() -> Iterator[TestClient]:
    app = create_app(_settings())
    with TestClient(app) as c:
        app.state.auth = _authenticator()
        yield c


@pytest.mark.parametrize("path", [EXPLANATION, COMMITTEE])
def test_streams_need_a_session(auth_client, path, valid_payload):
    response = auth_client.post(path, json=valid_payload)
    assert response.status_code == 401


def test_advisor_can_stream_both(auth_client, valid_payload):
    headers = bearer(ANALYST)
    schedules = auth_client.post("/api/v1/schedules", json=valid_payload, headers=headers).json()
    explanation = auth_client.post(
        EXPLANATION, json=_explanation_body(schedules["schedules"][1]), headers=headers
    )
    committee = auth_client.post(COMMITTEE, json=valid_payload, headers=headers)
    assert explanation.status_code == 200
    assert committee.status_code == 200
    assert events(committee)[-1][0] == "done"


def test_openapi_documents_the_streams(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path in (EXPLANATION, COMMITTEE):
        content = paths[path]["post"]["responses"]["200"]["content"]
        assert "text/event-stream" in content
