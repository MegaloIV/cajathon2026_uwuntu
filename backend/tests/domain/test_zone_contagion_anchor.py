"""Contagio por proveedor, temporada de la zona e ingreso anclado al mes evaluado."""

from dataclasses import replace

import numpy as np
import pytest

from app.domain.cash_flow import (
    SUPPLIER_CONTAGION,
    drop_by_scenario,
    expected_business_income,
)
from app.domain.contract import DataContext, LoanRequest, Parameters, ZoneSeason
from app.domain.engine import generate_schedules
from app.domain.season import (
    ZONE_MAX_WEIGHT,
    client_seasonality,
    income_scale,
    monthly_factors,
    zone_season_weight,
)

HARVEST = np.array([0.4, 0.4, 0.6, 1.6, 2.0, 1.8, 1.0, 0.6, 0.6, 0.8, 1.0, 1.2])
HARVEST = HARVEST / HARVEST.mean()


def _zone(**changes: object) -> ZoneSeason:
    base = ZoneSeason(seasonality=HARVEST, main_sector="agriculture", hhi=0.11, reliable=True)
    return replace(base, **changes)


def _with_zone(ctx: DataContext, zone: ZoneSeason | None) -> DataContext:
    return replace(ctx, zone_season={} if zone is None else {"el_porvenir": zone})


# --- contagio ---------------------------------------------------------------


def test_supplier_contagion_raises_the_shock_when_the_supplier_falls_more(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    base = drop_by_scenario(shoemaker_request, ctx)
    shock = {sc: {**v, "agriculture": 0.9} for sc, v in ctx.shock.items()}
    linked = replace(
        ctx,
        shock=shock,
        supplier_business_type={**ctx.supplier_business_type, "footwear": "agriculture"},
    )
    drop = drop_by_scenario(shoemaker_request, linked)
    assert np.all(drop >= base)
    assert np.any(drop > base)
    # footwear propio = 0.6 en el Niño extremo; 0.5 × 0.9 = 0.45 no lo supera
    assert SUPPLIER_CONTAGION * 0.9 < 0.6
    assert drop[3] == pytest.approx(base[3])


def test_supplier_contagion_uses_the_supplier_shock_in_each_scenario(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    shock = {sc: {**v, "agriculture": 1.0} for sc, v in ctx.shock.items()}
    linked = replace(
        ctx,
        shock=shock,
        supplier_business_type={**ctx.supplier_business_type, "footwear": "agriculture"},
    )
    drop = drop_by_scenario(shoemaker_request, linked)
    base = drop_by_scenario(shoemaker_request, ctx)
    # en "normal" el giro no cae, pero el proveedor sí: se siente la mitad de su golpe
    assert base[0].max() == 0
    assert drop[0].max() > 0
    # caída = golpe × exposición × forma de lluvia: el cociente con el Niño extremo
    # (golpe propio 0.6, mayor que 0.5 × 1.0) es el cociente de los golpes
    assert drop[0].max() / drop[3].max() == pytest.approx(SUPPLIER_CONTAGION * 1.0 / 0.6)


def test_supplier_contagion_does_not_change_a_business_that_is_its_own_supplier(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    explicit = replace(ctx, supplier_business_type={"footwear": "footwear"})
    assert np.array_equal(
        drop_by_scenario(shoemaker_request, explicit),
        drop_by_scenario(shoemaker_request, ctx),
    )


def test_supplier_without_shock_falls_back_to_the_own_shock(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    orphan = replace(ctx, supplier_business_type={"footwear": "does_not_exist"})
    assert np.array_equal(
        drop_by_scenario(shoemaker_request, orphan), drop_by_scenario(shoemaker_request, ctx)
    )


# --- temporada de la zona ---------------------------------------------------


def test_reliable_agricultural_zone_changes_the_seasonality(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    with_zone = _with_zone(ctx, _zone())
    mixed = client_seasonality("footwear", "el_porvenir", with_zone)
    assert not np.allclose(mixed, ctx.seasonality["footwear"])


@pytest.mark.parametrize(
    "zone",
    [
        None,
        _zone(main_sector="construction"),
        _zone(main_sector=None),
        _zone(reliable=False),
        _zone(seasonality=np.zeros(12)),
        _zone(seasonality=np.full(12, np.nan)),
        _zone(seasonality=np.ones(5)),
    ],
)
def test_zone_that_does_not_count_leaves_the_business_seasonality(
    ctx: DataContext, zone: ZoneSeason | None
) -> None:
    assert zone_season_weight(zone) == 0.0
    mixed = client_seasonality("footwear", "el_porvenir", _with_zone(ctx, zone))
    assert np.array_equal(mixed, ctx.seasonality["footwear"])


def test_zone_weight_stays_between_zero_and_the_cap() -> None:
    for hhi in (0.0, 0.05, 0.25, 0.9, 1.0):
        w = zone_season_weight(_zone(hhi=hhi))
        assert 0.0 <= w <= ZONE_MAX_WEIGHT


def test_zone_weight_matches_the_paijan_case() -> None:
    amplitude_target = 0.2153
    season = np.ones(12)
    season[0] = 1 + amplitude_target / 2
    season[1] = 1 - amplitude_target / 2
    zone = ZoneSeason(seasonality=season, main_sector="agriculture", hhi=0.1096, reliable=True)
    assert zone_season_weight(zone) == pytest.approx(0.094, abs=0.002)


def test_zone_mix_keeps_the_average_at_one(ctx: DataContext) -> None:
    mixed = client_seasonality("footwear", "el_porvenir", _with_zone(ctx, _zone(hhi=0.5)))
    assert mixed.mean() == pytest.approx(1.0)


# --- ingreso anclado al mes de la evaluación --------------------------------


def test_income_scale_without_evaluation_month_is_the_typical_income(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    profile = shoemaker_request.profile
    f = monthly_factors(profile, ctx.seasonality["footwear"])
    assert income_scale(profile, f) == profile.typical_monthly_income
    income = expected_business_income(shoemaker_request, ctx)
    assert income == pytest.approx(
        profile.typical_monthly_income * f[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]]
    )


def test_evaluating_at_the_peak_gives_a_lower_valley_than_at_the_trough(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    f = monthly_factors(shoemaker_request.profile, ctx.seasonality["footwear"])
    peak, trough = int(np.argmax(f)) + 1, int(np.argmin(f)) + 1
    at_peak = replace(
        shoemaker_request, profile=replace(shoemaker_request.profile, evaluation_month=peak)
    )
    at_trough = replace(
        shoemaker_request, profile=replace(shoemaker_request.profile, evaluation_month=trough)
    )
    valley_peak = expected_business_income(at_peak, ctx)[trough - 1]
    valley_trough = expected_business_income(at_trough, ctx)[trough - 1]
    assert valley_peak < valley_trough
    # el mes evaluado cae exactamente en el ingreso declarado
    assert expected_business_income(at_peak, ctx)[peak - 1] == pytest.approx(6_000.0)
    assert valley_trough == pytest.approx(6_000.0)


def test_evaluating_a_month_without_income_is_rejected(
    ctx: DataContext, shoemaker_request: LoanRequest
) -> None:
    profile = replace(shoemaker_request.profile, no_income_months=[7], evaluation_month=7)
    f = monthly_factors(profile, ctx.seasonality["footwear"])
    with pytest.raises(ValueError, match="no tiene ingreso"):
        income_scale(profile, f)


@pytest.mark.parametrize("month", [0, 13, -1])
def test_engine_rejects_an_evaluation_month_out_of_range(
    ctx: DataContext, parameters: Parameters, shoemaker_request: LoanRequest, month: int
) -> None:
    req = replace(
        shoemaker_request, profile=replace(shoemaker_request.profile, evaluation_month=month)
    )
    with pytest.raises(ValueError, match="entre 1 y 12"):
        generate_schedules(req, "inactive", ctx, parameters)


def test_engine_rejects_an_evaluation_month_without_income(
    ctx: DataContext, parameters: Parameters, shoemaker_request: LoanRequest
) -> None:
    profile = replace(shoemaker_request.profile, no_income_months=[7], evaluation_month=7)
    with pytest.raises(ValueError, match="sin ingreso"):
        generate_schedules(replace(shoemaker_request, profile=profile), "inactive", ctx, parameters)


def test_engine_guarantees_hold_with_zone_contagion_and_anchored_income(
    ctx: DataContext, parameters: Parameters, shoemaker_request: LoanRequest
) -> None:
    linked = replace(
        _with_zone(ctx, _zone(hhi=0.5)),
        supplier_business_type={**ctx.supplier_business_type, "footwear": "agriculture"},
    )
    profile = replace(shoemaker_request.profile, evaluation_month=2)
    result = generate_schedules(
        replace(shoemaker_request, profile=profile), "watch", linked, parameters
    )
    fixed, seasonal = result.schedules[0], result.schedules[1]
    assert seasonal.lender_pv >= fixed.lender_pv - 1e-6
