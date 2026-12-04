"""Cartera: se evalúa una vez por estado ENFEN, con los mismos números que el cálculo directo."""

import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import app.api.portfolio_service as service_module
from app.api.deps import parameters_from
from app.api.portfolio_service import PortfolioService
from app.domain.contract import SCENARIOS
from app.domain.portfolio import aggregate_portfolio, evaluate_clients, simulate_portfolio
from app.main import create_app
from tests.api.conftest import offline_settings

SIMULATION = "/api/v1/portfolio/simulation"
ENFEN = "/api/v1/enfen/status"


@pytest.fixture
def evaluations(monkeypatch):
    """Cuenta cuántas veces se evalúa la cartera de verdad (clientes por llamada)."""
    calls: list[int] = []

    def counting(portfolio, *args, **kwargs):
        calls.append(len(portfolio))
        return evaluate_clients(portfolio, *args, **kwargs)

    monkeypatch.setattr(service_module, "evaluate_clients", counting)
    return calls


def _expected(client, scenario, zones=None):
    state = client.app.state
    loans = [x for x in state.portfolio if zones is None or x.zone in zones]
    status = state.enfen.current().status
    return simulate_portfolio(
        loans, scenario, status, state.context, parameters_from(offline_settings())
    )


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_response_has_the_same_numbers_as_the_direct_backtest(client, scenario):
    body = client.post(SIMULATION, json={"scenario": scenario}).json()
    expected = _expected(client, scenario)
    assert body["n_clients"] == expected.n_clients
    for got, want in zip(body["results"], expected.results, strict=True):
        assert got["kind"] == want.kind
        assert got["pct_late"] == round(want.pct_late, 4)
        assert got["refinancings_avoided"] == want.refinancings_avoided
        assert got["total_lender_pv"] == round(want.total_lender_pv, 2)
        assert got["pct_payment_pressure"] == round(want.pct_payment_pressure, 4)


def test_zone_filter_matches_the_direct_backtest(client):
    zones = ["el_porvenir"]
    body = client.post(SIMULATION, json={"scenario": "strong_nino", "zones": zones}).json()
    expected = _expected(client, "strong_nino", zones)
    assert body["n_clients"] == expected.n_clients > 0
    assert [r["pct_late"] for r in body["results"]] == [
        round(r.pct_late, 4) for r in expected.results
    ]


def test_all_scenarios_and_zones_share_one_evaluation(client, evaluations):
    for scenario in SCENARIOS:
        assert client.post(SIMULATION, json={"scenario": scenario}).status_code == 200
    client.post(SIMULATION, json={"scenario": "normal", "zones": ["el_porvenir"]})
    assert evaluations == [len(client.app.state.portfolio)]


def test_unknown_zone_fails_before_evaluating(client, evaluations):
    response = client.post(SIMULATION, json={"scenario": "normal", "zones": ["atlantida"]})
    assert response.status_code == 422
    assert evaluations == []


@pytest.mark.parametrize("status", ["inactive", "watch", "alert"])
def test_enfen_status_does_not_change_the_portfolio_numbers(client, evaluations, status):
    """El ENFEN solo pondera los escenarios: la cartera da lo mismo con cualquier estado.

    Por eso la caché no depende del ENFEN. Si el motor algún día usa el estado dentro de
    cada escenario, este test falla y hay que volver a incluirlo en la llave.
    """
    client.put(ENFEN, json={"status": status})
    for scenario in SCENARIOS:
        body = client.post(SIMULATION, json={"scenario": scenario}).json()
        expected = _expected(client, scenario)  # directo, con el estado vigente
        assert [r["pct_late"] for r in body["results"]] == [
            round(r.pct_late, 4) for r in expected.results
        ]
        assert [r["total_lender_pv"] for r in body["results"]] == [
            round(r.total_lender_pv, 2) for r in expected.results
        ]
    assert len(evaluations) == 1


def test_enfen_change_keeps_the_cached_portfolio(client, evaluations):
    client.put(ENFEN, json={"status": "inactive"})
    before = client.post(SIMULATION, json={"scenario": "strong_nino"}).json()
    client.put(ENFEN, json={"status": "alert"})
    after = client.post(SIMULATION, json={"scenario": "strong_nino"}).json()
    assert after == before
    assert len(evaluations) == 1


def test_per_client_outcomes_do_not_depend_on_the_enfen_status(client):
    state = client.app.state
    p = parameters_from(offline_settings())
    runs = [
        evaluate_clients(state.portfolio, status, state.context, p)
        for status in ("inactive", "watch", "alert")
    ]
    assert runs[0] == runs[1] == runs[2]


def test_aggregating_outcomes_is_the_same_as_simulating(client):
    state = client.app.state
    p = parameters_from(offline_settings())
    status = state.enfen.current().status
    outcomes = evaluate_clients(state.portfolio, status, state.context, p)
    for scenario in SCENARIOS:
        assert aggregate_portfolio(outcomes, scenario) == simulate_portfolio(
            state.portfolio, scenario, status, state.context, p
        )


def test_processes_give_the_same_results_as_one(client):
    state = client.app.state
    p = parameters_from(offline_settings())
    portfolio = (state.portfolio * 3)[:90]  # alcanza para repartirlo en varios procesos
    serial = PortfolioService(0).outcomes(portfolio, state.context, p)
    parallel_service = PortfolioService(2)
    try:
        parallel = parallel_service.outcomes(portfolio, state.context, p)
    finally:
        parallel_service.close()
    assert parallel == serial  # mismo orden y mismos números, sin diferencia en el decimal


def test_a_different_seed_is_a_different_cache_entry(client):
    state = client.app.state
    service = PortfolioService(0)
    p = parameters_from(offline_settings())
    portfolio = state.portfolio[:5]
    a = service.outcomes(portfolio, state.context, p)
    b = service.outcomes(portfolio, state.context, replace(p, seed=p.seed + 1))
    assert service.cached_entries() == 2
    assert a != b


def test_precompute_in_background_leaves_the_portfolio_ready(evaluations):
    settings = offline_settings().model_copy(update={"portfolio_precompute": True})
    app = create_app(settings)
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200  # el arranque no esperó al cálculo
        service = app.state.portfolio_service
        deadline = time.monotonic() + 60
        while service.cached_entries() == 0 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert service.cached_entries() == 1
        calls_before = len(evaluations)
        assert c.post(SIMULATION, json={"scenario": "normal"}).status_code == 200
        assert len(evaluations) == calls_before  # ya estaba calculada
