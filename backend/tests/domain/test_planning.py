"""Calendario, riesgo y saldos de la planificación regional."""

from dataclasses import asdict, replace
from datetime import date
from itertools import pairwise

import numpy as np
import pytest

from app.domain.planning import (
    CAMPAIGN_FLOOR,
    PERU_CAMPAIGNS,
    VERY_HIGH_RISK,
    Campaign,
    campaign_shares,
    campaign_target,
    climate_target_factor,
    lending_targets,
    monthly_lending_base,
    plan_zones,
    zone_campaign,
)
from app.domain.scenarios import scenario_probabilities
from app.schemas.planning import PlanningRow


@pytest.mark.parametrize("months", [1, 12, 24])
def test_rows_order_and_year_boundary(ctx, parameters, months):
    rows = plan_zones([], "inactive", ctx, parameters, date(2026, 11, 30), months)
    assert len(rows) == len(ctx.zone_exposure) * months
    assert [(r.zone, r.month) for r in rows] == sorted((r.zone, r.month) for r in rows)
    assert rows[0].month == "2026-11"
    if months > 2:
        assert rows[2].month == "2027-01"
    assert all(PlanningRow.model_validate(asdict(r)).zone == r.zone for r in rows)


@pytest.mark.parametrize("status", ["inactive", "watch", "alert"])
def test_risk_formula_ranges_and_seasonality(ctx, parameters, status):
    rows = plan_zones([], status, ctx, parameters, date(2027, 1, 1))
    baseline = plan_zones([], "inactive", ctx, parameters, date(2027, 1, 1))
    factor = (1 - scenario_probabilities(status, ctx)["normal"]) / (
        1 - scenario_probabilities("inactive", ctx)["normal"]
    )
    for row, base in zip(rows, baseline, strict=True):
        assert row.risk >= base.risk
        assert row.risk == pytest.approx(min(1, base.risk * factor))
        assert 0 <= row.risk <= 1
        assert 0 <= row.collection_weight <= 1
        assert 0.2 <= row.lending_target_factor <= 1
        assert row.exposed_portfolio == 0
        if row.zone == "trujillo_cercado":
            assert row.lending_target_factor == 1
    exposed = {r.month: r for r in rows if r.zone == "el_porvenir"}
    assert exposed["2027-02"].lending_target_factor < 1
    assert exposed["2027-02"].collection_weight > exposed["2027-07"].collection_weight


def test_outstanding_principal_calendar_and_aggregation(ctx, parameters, shoemaker_request):
    req = replace(shoemaker_request, amount=1200, annual_rate=0, term_months=3)
    rows = plan_zones([req], "alert", ctx, parameters, date(2026, 12, 1), 6)
    amounts = [r.exposed_portfolio for r in rows if r.zone == req.zone]
    assert amounts == pytest.approx([0, 1200, 800, 400, 0, 0])
    assert all(r.exposed_portfolio == 0 for r in rows if r.zone != req.zone)
    second = replace(req, start_month=date(2027, 2, 1))
    combined = plan_zones([req, second], "inactive", ctx, parameters, date(2026, 12, 1), 6)
    assert [r.exposed_portfolio for r in combined if r.zone == req.zone] == pytest.approx(
        [0, 1200, 2000, 1200, 400, 0]
    )


def test_interest_bearing_balance_decreases(ctx, parameters, shoemaker_request):
    rows = plan_zones([shoemaker_request], "alert", ctx, parameters, date(2027, 1, 1))
    amounts = [r.exposed_portfolio for r in rows if r.zone == shoemaker_request.zone]
    assert amounts[0] == shoemaker_request.amount
    assert all(a > b > 0 for a, b in pairwise(amounts))


@pytest.mark.parametrize("risk", [0, 0.3, 0.6, 1])
def test_exact_threshold_and_saturation(ctx, parameters, risk):
    ctx = replace(ctx, zone_exposure={"zona": 1}, zone_monthly_risk={"zona": np.full(12, risk)})
    row = plan_zones([], "inactive", ctx, parameters, date(2027, 1, 1), 1)[0]
    assert row.lending_target_factor == pytest.approx(
        max(0.2, min(1, 1 - 0.8 * (risk - 0.3) / 0.7))
    )
    assert row.collection_weight == pytest.approx(0.2 + 0.6 * min(1, risk / 0.6))
    if risk == 1:
        assert plan_zones([], "alert", ctx, parameters, date(2027, 1, 1), 1)[0].risk == 1


def test_invalid_horizon_threshold_and_baseline(ctx, parameters):
    with pytest.raises(ValueError, match="horizonte"):
        plan_zones([], "inactive", ctx, parameters, date(2027, 1, 1), 0)
    for threshold in (0, 1):
        with pytest.raises(ValueError, match="umbral"):
            plan_zones(
                [],
                "inactive",
                ctx,
                replace(parameters, zone_alert_threshold=threshold),
                date(2027, 1, 1),
            )
    ctx = replace(ctx, base_probabilities={s: float(s == "normal") for s in ctx.base_probabilities})
    with pytest.raises(ValueError, match="probabilidad"):
        plan_zones([], "inactive", ctx, parameters, date(2027, 1, 1))


# ---------------------------------------------------------------------------------
# Campañas comerciales y meta en soles
# ---------------------------------------------------------------------------------

CHRISTMAS = next(c for c in PERU_CAMPAIGNS if c.id == "christmas")


def test_campaign_calendar_matches_peruvian_campaigns():
    months = {c.id: c.months for c in PERU_CAMPAIGNS}
    assert months == {
        "school": (2, 3),
        "mothers_day": (5,),
        "independence_day": (7,),
        "christmas": (12,),
    }
    assert all(1 <= m <= 12 for c in PERU_CAMPAIGNS for m in c.months)


@pytest.mark.parametrize("risk", [0.4, 0.5, 0.6, 0.69])
def test_campaign_keeps_target_above_floor_in_moderate_rain(risk):
    target = campaign_target(risk, 0.3, CHRISTMAS)
    assert climate_target_factor(risk, 0.3) < 1
    assert target.factor >= CAMPAIGN_FLOOR
    assert target.factor == pytest.approx(max(CAMPAIGN_FLOOR, climate_target_factor(risk, 0.3)))
    assert target.campaign == "Navidad"
    assert "Navidad" in target.reason


def test_campaign_keeps_normal_target_without_rain():
    target = campaign_target(0.1, 0.3, CHRISTMAS)
    assert (target.factor, target.reason) == (1.0, "Se mantiene por Navidad")


@pytest.mark.parametrize("risk", [VERY_HIGH_RISK, 0.85, 1.0])
def test_heavy_rain_lowers_target_even_in_campaign(risk):
    target = campaign_target(risk, 0.3, CHRISTMAS)
    assert target.factor == pytest.approx(climate_target_factor(risk, 0.3))
    assert target.factor < CAMPAIGN_FLOOR
    assert target.reason == "Baja por lluvias fuertes, aun en Navidad"


def test_without_campaign_target_is_the_climate_one():
    assert campaign_target(0.6, 0.3, None).reason == "Baja por lluvias"
    assert campaign_target(0.6, 0.3, None).factor == pytest.approx(climate_target_factor(0.6, 0.3))
    assert campaign_target(0.1, 0.3, None).campaign is None


def test_campaign_shares_by_amount_and_zone_mix(shoemaker_request):
    retail = replace(shoemaker_request, business_type="seasonal_retail", amount=3000)
    farm = replace(shoemaker_request, business_type="agriculture", amount=1000)
    sector_of = {"seasonal_retail": "retail", "agriculture": "agriculture"}
    mix = {"el_porvenir": [("agriculture", 1.0)], "otra": [("seasonal_retail", 0.4)]}
    shares = campaign_shares([retail, farm], sector_of, CHRISTMAS, mix)
    assert shares["el_porvenir"] == pytest.approx(0.75)  # la cartera manda sobre el padrón
    assert shares["otra"] == pytest.approx(0.4)


def test_zone_campaign_needs_campaign_month_and_commercial_share():
    shares = {"christmas": {"comercial": 0.6, "agricola": 0.1}}
    assert zone_campaign("comercial", 12, PERU_CAMPAIGNS, shares) == CHRISTMAS
    assert zone_campaign("comercial", 11, PERU_CAMPAIGNS, shares) is None
    assert zone_campaign("agricola", 12, PERU_CAMPAIGNS, shares) is None


def test_lending_targets_keep_christmas_target_in_commercial_rainy_zone(ctx, parameters):
    ctx = replace(
        ctx,
        zone_exposure={"comercial": 1.0, "agricola": 1.0},
        zone_monthly_risk={"comercial": np.full(12, 0.5), "agricola": np.full(12, 0.5)},
    )
    rows = plan_zones([], "inactive", ctx, parameters, date(2026, 11, 1), 2)
    shares = {"christmas": {"comercial": 0.9, "agricola": 0.0}}
    targets = lending_targets(rows, parameters.zone_alert_threshold, PERU_CAMPAIGNS, shares)
    by_key = {(r.zone, r.month): t for r, t in zip(rows, targets, strict=True)}
    assert by_key[("comercial", "2026-12")].factor == CAMPAIGN_FLOOR
    assert by_key[("comercial", "2026-12")].campaign == "Navidad"
    assert by_key[("agricola", "2026-12")].factor < CAMPAIGN_FLOOR
    assert by_key[("agricola", "2026-12")].campaign is None
    # Sin campaña (noviembre), la meta es la misma de plan_zones.
    november = by_key[("comercial", "2026-11")]
    row = next(r for r in rows if (r.zone, r.month) == ("comercial", "2026-11"))
    assert november.factor == pytest.approx(row.lending_target_factor)


def test_monthly_lending_base_uses_last_twelve_months(shoemaker_request):
    old = replace(shoemaker_request, start_month=date(2025, 1, 1), amount=99_000)
    recent = replace(shoemaker_request, start_month=date(2026, 12, 1), amount=12_000)
    other = replace(recent, zone="la_esperanza", start_month=date(2026, 1, 1), amount=6_000)
    base = monthly_lending_base([old, recent, other])
    assert base == pytest.approx({"el_porvenir": 1_000, "la_esperanza": 500})
    assert monthly_lending_base([]) == {}
    with pytest.raises(ValueError, match="ventana"):
        monthly_lending_base([recent], 0)


def test_invalid_campaign_floor():
    campaign = Campaign("x", "X", (1,), frozenset(), "X")
    with pytest.raises(ValueError, match="piso"):
        campaign_target(0.5, 0.3, campaign, floor=0)
