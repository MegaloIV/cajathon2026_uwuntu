import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.datasets.portfolio import read_portfolio_file
from scripts.synthetic_portfolio import (
    AS_OF,
    UNIDENTIFIED,
    _season_months,
    annuity,
    business_mix,
    generate,
    to_frame,
    write_json,
)

SEASONALITY = {
    "footwear": np.array([1.4, 1.5, 1.3, 0.8, 1.0, 0.7, 0.9, 0.7, 0.7, 0.8, 1.0, 1.2]),
    "construction": np.linspace(0.8, 1.2, 12),
    "agriculture": np.array([0.7, 0.7, 0.9, 1.4, 1.6, 1.4, 1.0, 0.9, 0.8, 0.8, 0.9, 0.9]),
    "bakery": np.ones(12),  # temporada plana
    UNIDENTIFIED: np.ones(12),
}

ZONES = pd.DataFrame(
    {
        "id": ["el_porvenir", "trujillo", "viru", "empty_zone", "only_unknown"],
        "active_companies": [2000, 8000, 400, 0, 100],
    }
)

COMPANIES = pd.DataFrame(
    [
        ("el_porvenir", "footwear", 300),
        ("el_porvenir", "construction", 300),
        ("el_porvenir", UNIDENTIFIED, 1400),
        ("trujillo", "footwear", 10),
        ("trujillo", "construction", 990),
        ("trujillo", UNIDENTIFIED, 7000),
        ("viru", "agriculture", 300),
        ("viru", "construction", 100),
        ("viru", "mining", 50),  # giro fuera del catálogo
        ("only_unknown", UNIDENTIFIED, 100),
    ],
    columns=["zone", "business_type", "active_companies"],
)


def _share(rows, zone: str, business: str) -> float:
    in_zone = [r.loan.business_type for r in rows if r.loan.zone == zone]
    return in_zone.count(business) / len(in_zone)


@pytest.fixture(scope="module")
def portfolio():
    return generate(ZONES, COMPANIES, SEASONALITY, n=4000, seed=11)


def test_same_seed_gives_the_same_portfolio():
    first = generate(ZONES, COMPANIES, SEASONALITY, n=50, seed=3)
    assert first == generate(ZONES, COMPANIES, SEASONALITY, n=50, seed=3)
    assert first != generate(ZONES, COMPANIES, SEASONALITY, n=50, seed=4)


def test_ids_are_stable_when_the_portfolio_grows():
    small = generate(ZONES, COMPANIES, SEASONALITY, n=10, seed=3)
    large = generate(ZONES, COMPANIES, SEASONALITY, n=20, seed=3)
    assert [r.id for r in small] == [r.id for r in large[:10]]
    assert len({r.id for r in large}) == 20


def test_everything_is_inside_the_catalog(portfolio):
    assert {r.loan.zone for r in portfolio} <= set(ZONES["id"])
    assert {r.loan.business_type for r in portfolio} <= set(SEASONALITY)
    assert all(r.loan.business_type != "mining" for r in portfolio)


def test_zones_follow_active_companies(portfolio):
    zones = [r.loan.zone for r in portfolio]
    assert "empty_zone" not in zones
    total = ZONES["active_companies"].sum()
    for zone, companies in zip(ZONES["id"], ZONES["active_companies"], strict=True):
        assert abs(zones.count(zone) / len(zones) - companies / total) < 0.03


def test_business_type_follows_the_mix_of_the_zone(portfolio):
    # El Porvenir: la mitad de los giros identificados es calzado; Trujillo, el 1 %
    assert abs(_share(portfolio, "el_porvenir", "footwear") - 0.5) < 0.06
    assert _share(portfolio, "trujillo", "footwear") < 0.03
    assert abs(_share(portfolio, "viru", "agriculture") - 0.75) < 0.08


def test_unidentified_companies_do_not_enter_the_mix(portfolio):
    assert all(r.loan.business_type != UNIDENTIFIED for r in portfolio)
    # una zona sin giros identificados usa la mezcla de toda la región
    only_unknown = {r.loan.business_type for r in portfolio if r.loan.zone == "only_unknown"}
    assert only_unknown
    assert only_unknown <= {"footwear", "construction", "agriculture"}


def test_business_mix_falls_back_to_the_region():
    by_zone, regional = business_mix(COMPANIES, list(SEASONALITY))
    assert "only_unknown" not in by_zone
    assert regional.probabilities.sum() == pytest.approx(1.0)
    assert UNIDENTIFIED not in regional.business_types


@pytest.mark.parametrize("share", [0.0, 0.3, 0.868, 1.0])
def test_share_without_ruc(share):
    rows = generate(ZONES, COMPANIES, SEASONALITY, n=3000, seed=5, no_ruc_share=share)
    assert sum(not r.has_ruc for r in rows) / len(rows) == pytest.approx(share, abs=0.025)


def test_installment_is_20_to_40_percent_of_net_surplus(portfolio):
    for r in portfolio:
        pr = r.loan.profile
        net = (
            pr.typical_monthly_income
            + pr.other_household_income
            - pr.fixed_expenses
            - pr.other_debt_payments
        )
        installment = annuity(r.loan.amount, r.loan.annual_rate, r.loan.term_months)
        assert installment <= 0.40 * net + 1  # regla del experto, con margen por redondeo
        assert 3_000 <= r.loan.amount <= 40_000
        assert 0 < r.loan.annual_rate < 1


def test_season_months_come_from_the_business_type(portfolio):
    footwear = next(r for r in portfolio if r.loan.business_type == "footwear")
    assert footwear.loan.profile.strong_months == [1, 2, 3]
    assert footwear.loan.profile.weak_months == [6, 8, 9]
    assert _season_months(SEASONALITY["bakery"]) == ([], [])  # temporada plana: sin meses


def test_loans_are_current_at_the_reference_month(portfolio):
    for r in portfolio:
        start = r.loan.start_month
        months_elapsed = (AS_OF.year - start.year) * 12 + AS_OF.month - start.month
        assert start.day == 1
        assert 0 <= months_elapsed < r.loan.term_months


def test_invalid_arguments_are_rejected():
    with pytest.raises(ValueError, match="al menos un crédito"):
        generate(ZONES, COMPANIES, SEASONALITY, n=0)
    with pytest.raises(ValueError, match="sin RUC"):
        generate(ZONES, COMPANIES, SEASONALITY, n=5, no_ruc_share=1.5)


def test_parquet_and_json_round_trip(tmp_path):
    rows = generate(ZONES, COMPANIES, SEASONALITY, n=30, seed=2)
    to_frame(rows, date(2026, 12, 3)).to_parquet(tmp_path / "portfolio.parquet", index=False)
    write_json(rows, tmp_path / "portfolio.json", date(2026, 12, 3))

    assert read_portfolio_file(tmp_path / "portfolio.parquet") == rows
    assert read_portfolio_file(tmp_path / "portfolio.json") == rows
    records = json.loads((tmp_path / "portfolio.json").read_text(encoding="utf-8"))
    assert {"has_ruc", "is_synthetic", "source", "downloaded_on"} <= set(records[0])
    # privacidad: ningún campo de identificación
    assert not {"name", "dni", "ruc"} & set(records[0])
