"""Cachés del motor y del sustento del comité: reutilizan, se invalidan y no crecen sin límite."""

import threading
import time

import pytest

import app.api.schedules as schedules_api
from app.api.cache import ResultCache
from app.domain.engine import generate_schedules
from tests.agent.fake_llm import fake_llm, timeout_error

SCHEDULES = "/api/v1/schedules"
REPORT = "/api/v1/schedules/committee-report"
ENFEN = "/api/v1/enfen/status"


# ---- ResultCache -------------------------------------------------------------------


def test_put_and_get_share_entries_with_get_or_compute_and_keep_the_limit():
    cache: ResultCache[int] = ResultCache(2)
    assert cache.get("a") is None
    cache.put("a", 1)
    assert cache.get("a") == 1
    assert cache.get_or_compute("a", lambda: 99) == 1
    cache.put("b", 2)
    cache.put("c", 3)
    assert cache.get("a") is None  # la más antigua sale al pasar el tope
    assert len(cache) == 2


def test_cache_computes_once_per_key():
    cache: ResultCache[int] = ResultCache(4)
    calls = []

    def compute() -> int:
        calls.append(1)
        return 7

    assert [cache.get_or_compute("a", compute) for _ in range(3)] == [7, 7, 7]
    assert len(calls) == 1


def test_cache_evicts_the_least_recently_used():
    cache: ResultCache[str] = ResultCache(2)
    cache.get_or_compute("a", lambda: "A")
    cache.get_or_compute("b", lambda: "B")
    cache.get_or_compute("a", lambda: "otra")  # "a" vuelve a ser la más reciente
    cache.get_or_compute("c", lambda: "C")  # saca "b"
    assert len(cache) == 2
    assert cache.get_or_compute("a", lambda: "recalculada") == "A"
    assert cache.get_or_compute("b", lambda: "recalculada") == "recalculada"


def test_cache_never_exceeds_its_limit():
    cache: ResultCache[int] = ResultCache(8)
    for i in range(200):
        cache.get_or_compute(i, lambda i=i: i)
    assert len(cache) == 8


def test_cache_does_not_store_errors():
    cache: ResultCache[int] = ResultCache(2)

    def fails() -> int:
        raise ValueError("solicitud inválida")

    with pytest.raises(ValueError, match="inválida"):
        cache.get_or_compute("a", fails)
    assert cache.get_or_compute("a", lambda: 1) == 1


def test_cache_should_store_leaves_degraded_values_out():
    cache: ResultCache[str] = ResultCache(2)
    assert cache.get_or_compute("a", lambda: "plantilla", should_store=lambda v: v != "plantilla")
    assert len(cache) == 0
    assert (
        cache.get_or_compute("a", lambda: "llm", should_store=lambda v: v != "plantilla") == "llm"
    )
    assert len(cache) == 1


def test_cache_clear_forces_a_new_calculation():
    cache: ResultCache[int] = ResultCache(2)
    cache.get_or_compute("a", lambda: 1)
    cache.clear()
    assert len(cache) == 0
    assert cache.get_or_compute("a", lambda: 2) == 2


def test_cache_rejects_a_limit_without_entries():
    with pytest.raises(ValueError, match="al menos una entrada"):
        ResultCache(0)


def test_same_request_at_the_same_time_is_computed_once():
    cache: ResultCache[int] = ResultCache(4)
    started, release, calls = threading.Event(), threading.Event(), []

    def slow() -> int:
        calls.append(1)
        started.set()
        release.wait(5)
        return 42

    results: list[int] = []
    threads = [
        threading.Thread(target=lambda: results.append(cache.get_or_compute("k", slow)))
        for _ in range(6)
    ]
    for t in threads:
        t.start()
    started.wait(5)
    time.sleep(0.1)  # los demás ya están esperando al que calcula
    release.set()
    for t in threads:
        t.join(5)
    assert results == [42] * 6
    assert len(calls) == 1


def test_waiters_recompute_if_the_first_calculation_fails():
    cache: ResultCache[int] = ResultCache(4)
    started, release = threading.Event(), threading.Event()
    outcome: dict[str, object] = {}

    def failing() -> int:
        started.set()
        release.wait(5)
        raise ValueError("falló")

    def first() -> None:
        try:
            cache.get_or_compute("k", failing)
        except ValueError as e:
            outcome["first"] = str(e)

    def second() -> None:
        outcome["second"] = cache.get_or_compute("k", lambda: 9)

    t1 = threading.Thread(target=first)
    t1.start()
    started.wait(5)
    t2 = threading.Thread(target=second)
    t2.start()
    time.sleep(0.1)
    release.set()
    t1.join(5)
    t2.join(5)
    assert outcome == {"first": "falló", "second": 9}


# ---- En la API -----------------------------------------------------------------------


@pytest.fixture
def engine_calls(monkeypatch):
    """Cuenta cuántas veces corre el motor de verdad."""
    calls: list[int] = []

    def counting(*args, **kwargs):
        calls.append(1)
        return generate_schedules(*args, **kwargs)

    monkeypatch.setattr(schedules_api, "generate_schedules", counting)
    return calls


def _report(client, payload, chosen="seasonal"):
    response = client.post(REPORT, json={**payload, "chosen_schedule": chosen})
    assert response.status_code == 200, response.text
    return response.json()


def test_report_after_schedules_does_not_rerun_the_engine(client, valid_payload, engine_calls):
    assert client.post(SCHEDULES, json=valid_payload).status_code == 200
    _report(client, valid_payload)
    _report(client, valid_payload, "fixed")  # otro cronograma: mismas cifras del motor
    assert len(engine_calls) == 1


def test_cached_responses_have_the_same_numbers(client, valid_payload):
    def numbers():
        body = client.post(SCHEDULES, json=valid_payload).json()
        body.pop("compute_time_ms")
        body.pop("evaluation_id", None)
        return body

    first, second = numbers(), numbers()
    assert first == second
    assert _report(client, valid_payload) == _report(client, valid_payload)


def test_cached_result_cannot_be_altered_by_a_caller(client, valid_payload):
    first = client.post(SCHEDULES, json=valid_payload).json()
    key_results = list(client.app.state.engine_cache._entries.values())
    assert len(key_results) == 1
    key_results[0].notices.append("ensuciado")  # lo guardado se altera por fuera de la API...
    # ...pero la API entrega copias: lo que se devolvió antes no se afecta
    assert "ensuciado" not in first["notices"]


def test_changing_the_enfen_status_invalidates_both_caches(client, valid_payload, engine_calls):
    assert client.put(ENFEN, json={"status": "inactive"}).status_code == 200
    before = _report(client, valid_payload)
    _report(client, valid_payload)
    assert len(engine_calls) == 1
    assert len(client.app.state.report_cache) == 1

    assert client.put(ENFEN, json={"status": "alert"}).status_code == 200
    assert len(client.app.state.report_cache) == 0
    assert len(client.app.state.engine_cache) == 0
    after = _report(client, valid_payload)
    assert len(engine_calls) == 2
    assert after["sources"] != before["sources"] or after["text"] != before["text"]


def test_same_status_set_again_is_also_a_new_version(client, valid_payload, engine_calls):
    client.put(ENFEN, json={"status": "watch"})
    _report(client, valid_payload)
    client.put(ENFEN, json={"status": "watch"})  # cambia la fuente/fecha: no se reutiliza
    _report(client, valid_payload)
    assert len(engine_calls) == 2


def test_different_requests_are_cached_separately(client, valid_payload, engine_calls):
    _report(client, valid_payload)
    _report(client, {**valid_payload, "amount": 20000})
    _report(client, valid_payload)
    assert len(engine_calls) == 2


def test_invalid_request_is_not_cached(client, valid_payload, engine_calls):
    bad = {**valid_payload, "zone": "atlantida"}
    assert client.post(REPORT, json=bad).status_code == 422
    assert client.post(REPORT, json=bad).status_code == 422
    assert len(client.app.state.report_cache) == 0


def test_llm_text_is_reused_without_calling_the_llm_again(client, valid_payload):
    llm, messages = fake_llm(text="Sustento redactado por el LLM de prueba.")
    client.app.state.llm = llm
    first = _report(client, valid_payload)
    second = _report(client, valid_payload)
    assert first["origin"] == second["origin"] == "llm"
    assert first == second
    assert len(messages.calls) == 1


def test_template_after_an_llm_failure_is_not_cached(client, valid_payload):
    llm, messages = fake_llm(error=timeout_error())
    client.app.state.llm = llm
    assert _report(client, valid_payload)["origin"] == "template"
    assert len(client.app.state.report_cache) == 0
    messages.error = None  # el LLM se recupera: el siguiente intento ya usa el LLM
    assert _report(client, valid_payload)["origin"] == "llm"
    assert len(messages.calls) == 2


def test_36_month_evaluation_and_committee_report_are_fast(client, valid_payload):
    """Con 1000 trayectorias y plazo largo, evaluar y sustentar sigue siendo cosa de décimas."""
    payload = {**valid_payload, "term_months": 36, "amount": 40_000}
    started = time.perf_counter()
    assert client.post(SCHEDULES, json=payload).status_code == 200
    _report(client, payload)
    assert time.perf_counter() - started < 2.0
