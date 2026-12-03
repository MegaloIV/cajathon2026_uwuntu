"""Backtest agregado, aceptación condicional y tiempo de la cartera sintética."""

from dataclasses import asdict, replace
from itertools import product
from time import perf_counter
from unittest.mock import patch

import pytest

from app.domain.engine import generate_schedules
from app.domain.metrics import lender_pv
from app.domain.portfolio import _classify_seasonal_notice, simulate_portfolio
from app.schemas.portfolio import PortfolioSimulationResponse


@pytest.fixture
def portfolio(ctx, shoemaker_request):
    clients = []
    for i, (business, zone) in enumerate(product(ctx.seasonality, ctx.zone_exposure)):
        for variant in range(2):
            profile = replace(
                shoemaker_request.profile,
                strong_months=[],
                weak_months=[],
                no_income_months=[8, 9] if business == "agriculture" else [],
                other_household_income=500.0 * variant,
            )
            clients.append(
                replace(
                    shoemaker_request,
                    business_type=business,
                    zone=zone,
                    amount=8_000.0 + 500 * i + 1_000 * variant,
                    term_months=12 + 6 * variant,
                    profile=profile,
                )
            )
    return [*clients, replace(shoemaker_request, business_type="inexistente")]


def test_varied_portfolio_shape_guarantees_and_time(ctx, parameters, portfolio):
    started = perf_counter()
    result = simulate_portfolio(portfolio, "strong_nino", "alert", ctx, parameters)
    elapsed = perf_counter() - started
    assert elapsed < 10
    assert result.n_clients == 32
    assert result.scenario == "strong_nino"
    assert [r.kind for r in result.results] == ["fixed", "seasonal", "seasonal_plan_b"]
    fixed, seasonal, reserve = result.results
    assert fixed.refinancings_avoided == 0
    assert reserve.pct_late <= seasonal.pct_late <= fixed.pct_late
    assert all(
        r.total_lender_pv >= sum(c.amount for c in portfolio[:-1]) - 1 for r in result.results
    )
    assert all(0 <= r.pct_late <= 1 for r in result.results)
    assert any("Se omitieron 1 clientes" in notice for notice in result.notices)
    assert PortfolioSimulationResponse.model_validate(asdict(result)).n_clients == 32


@pytest.mark.parametrize("scenario", ["normal", "heavy_rains", "strong_nino", "extreme_nino"])
def test_aggregates_individual_results_and_conditional_pv(
    ctx, parameters, shoemaker_request, scenario
):
    clients = [shoemaker_request, replace(shoemaker_request, zone="trujillo_cercado", amount=7_000)]
    individual = [
        generate_schedules(c, "alert", ctx, replace(parameters, n_paths=73)) for c in clients
    ]
    result = simulate_portfolio(clients, scenario, "alert", ctx, parameters, n_paths=73)
    for index, aggregate in enumerate(result.results):
        schedules = [r.schedules[index] for r in individual]
        assert aggregate.pct_late == pytest.approx(sum(s.p_late[scenario] for s in schedules) / 2)
        assert aggregate.refinancings_avoided == round(
            sum(
                max(0, r.schedules[0].p_late[scenario] - r.schedules[index].p_late[scenario])
                for r in individual
            )
        )
        expected_pv = sum(
            lender_pv([v for _, v in s.plan_b.installments_if_accepted], c.annual_rate)
            if s.kind == "seasonal_plan_b" and scenario != "normal" and s.plan_b is not None
            else s.lender_pv
            for c, s in zip(clients, schedules, strict=True)
        )
        assert aggregate.total_lender_pv == pytest.approx(expected_pv)
    assert parameters.n_paths == 1000


@pytest.mark.parametrize("invalid", [False, True])
def test_empty_or_all_unknown_clients(ctx, parameters, shoemaker_request, invalid):
    clients = [replace(shoemaker_request, zone="inexistente")] if invalid else []
    result = simulate_portfolio(clients, "normal", "inactive", ctx, parameters)
    assert result.n_clients == 0
    assert result.notices
    assert len(result.results) == 3
    assert all(
        r.pct_late == r.total_lender_pv == r.refinancings_avoided == 0 for r in result.results
    )
    if invalid:
        assert any("Se omitieron 1 clientes" in n for n in result.notices)


@pytest.mark.parametrize("field", ["amount", "term_months"])
def test_invalid_client_is_omitted(ctx, parameters, shoemaker_request, field):
    invalid = replace(shoemaker_request, **{field: 0})
    result = simulate_portfolio([invalid, shoemaker_request], "normal", "inactive", ctx, parameters)
    expected = simulate_portfolio([shoemaker_request], "normal", "inactive", ctx, parameters)
    assert result.n_clients == 1
    assert result.results == expected.results
    assert result.notices == [
        *expected.notices,
        "Se omitieron 1 clientes con datos inválidos "
        "(sin datos de giro o zona: 0; otros datos inválidos: 1).",
    ]


def test_invalid_path_count_is_rejected(ctx, parameters):
    with pytest.raises(ValueError, match="trayectorias"):
        simulate_portfolio([], "normal", "inactive", ctx, parameters, n_paths=0)


@pytest.mark.parametrize(
    ("notice", "category"),
    [
        (
            "Se relajó ε de 0.10 a 0.15 porque no había cronograma pagable con el valor original.",
            "se relajó ε",
        ),
        (
            "Ningún cronograma es pagable en el 50% de los casos simulados; se respeta la regla "
            "de capacidad (cuota de hasta 40% del excedente promedio).",
            "solo cumple la regla de capacidad",
        ),
        (
            "El crédito supera la capacidad de pago (cuota de hasta 40% del excedente promedio). "
            "Con este plazo, el monto máximo recomendable es S/ 1,234.",
            "el crédito supera la capacidad de pago",
        ),
        (
            "El excedente del hogar no alcanza para pagar en algunos meses, "
            "ni con la cuota mínima.",
            "el crédito supera la capacidad de pago",
        ),
        (
            "No hay cronograma estacional que cumpla las reglas: se usa el fijo.",
            "se usó el cronograma fijo",
        ),
        ("Otro aviso ajeno al cronograma estacional", None),
    ],
)
def test_classify_seasonal_notice(notice, category):
    assert _classify_seasonal_notice(notice) == category


def test_large_portfolio_counts_clients_by_notice_category(ctx, parameters, shoemaker_request):
    base = generate_schedules(shoemaker_request, "inactive", ctx, replace(parameters, n_paths=20))
    notices = [
        *[f"Se relajó ε de 0.10 a {i / 100:.2f}" for i in range(15, 27)],
        *["Ningún cronograma es pagable en el 50% de los casos simulados"] * 8,
        *[f"El crédito supera la capacidad de pago; monto máximo S/ {i}" for i in range(10)],
        *["El excedente del hogar no alcanza para pagar en algunos meses"] * 5,
        *["No hay cronograma estacional que cumpla las reglas: se usa el fijo."] * 5,
    ]
    results = [replace(base, notices=[notice, notice]) for notice in notices]
    clients = [replace(shoemaker_request, amount=8000 + i) for i in range(40)]
    clients += [replace(shoemaker_request, zone="inexistente"), shoemaker_request]
    with patch(
        "app.domain.portfolio.generate_schedules",
        side_effect=[*results, ValueError("Zona sin datos"), ValueError("Otros datos inválidos")],
    ):
        result = simulate_portfolio(clients, "normal", "inactive", ctx, parameters)
    assert result.n_clients == 40
    assert len(result.notices) <= 6
    assert set(result.notices) == {
        "12 clientes: se relajó ε",
        "8 clientes: solo cumple la regla de capacidad",
        "15 clientes: el crédito supera la capacidad de pago",
        "5 clientes: se usó el cronograma fijo",
        "Se omitieron 2 clientes con datos inválidos "
        "(sin datos de giro o zona: 1; otros datos inválidos: 1).",
    }
    assert sum(int(notice.split()[0]) for notice in result.notices[:-1]) == 40
