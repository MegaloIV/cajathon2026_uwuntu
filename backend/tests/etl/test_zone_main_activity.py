import json

import numpy as np
import pandas as pd
import pytest

from scripts.zone_main_activity import (
    GENERIC_TYPE,
    MIN_IDENTIFIED_COMPANIES,
    build,
    build_tables,
    business_mix,
    summarize,
    zone_seasonality,
)

SECTOR_OF = {
    "agriculture": "agriculture",
    "grocery": "retail",
    "footwear": "footwear",
    GENERIC_TYPE: "services",
}
AGRO = np.array([0.5, 0.5, 1.0, 1.5, 2.0, 1.5, 1.0, 0.5, 0.5, 1.0, 1.0, 1.0])


def _seasonality() -> pd.DataFrame:
    rows = [("agriculture", m + 1, float(f)) for m, f in enumerate(AGRO)]
    rows += [("retail", m, 1.0) for m in range(1, 13)]  # comercio plano
    return pd.DataFrame(rows, columns=["sector", "month", "factor"])


def _companies() -> pd.DataFrame:
    rows = [
        # valle agrícola: 30 + 10 identificadas; los "otros" no cuentan
        ("valle", "agriculture", 30),
        ("valle", "grocery", 10),
        ("valle", GENERIC_TYPE, 500),
        # sierra: 5 empresas
        ("sierra", "agriculture", 2),
        ("sierra", "footwear", 3),
    ]
    return pd.DataFrame(rows, columns=["zone", "business_type", "active_companies"])


def _tables(min_companies: int = MIN_IDENTIFIED_COMPANIES) -> tuple[pd.DataFrame, pd.DataFrame]:
    return build_tables(
        _companies(), SECTOR_OF, _seasonality(), ["valle", "sierra", "vacia"], min_companies
    )


def test_mix_leaves_out_unidentified_business_types():
    mix = business_mix(_companies())
    assert mix["valle"] == {"agriculture": 30.0, "grocery": 10.0}


def test_main_activity_share_top3_and_hhi():
    out = summarize({"agriculture": 30.0, "grocery": 10.0})
    assert out.main_business_type == "agriculture"
    assert out.main_share == pytest.approx(0.75)
    assert out.hhi == pytest.approx(0.75**2 + 0.25**2)
    assert out.identified_companies == 40
    assert json.loads(out.top3) == [
        {"business_type": "agriculture", "share": 0.75},
        {"business_type": "grocery", "share": 0.25},
    ]


def test_top3_keeps_three_and_breaks_ties_by_id():
    out = summarize({"d": 1.0, "c": 1.0, "b": 1.0, "a": 1.0})
    assert out.main_business_type == "a"
    assert [t["business_type"] for t in json.loads(out.top3)] == ["a", "b", "c"]
    assert out.hhi == pytest.approx(0.25)


def test_zone_without_companies_is_empty():
    out = summarize({})
    assert (out.main_business_type, out.main_share, out.hhi, out.top3) == (None, 0.0, 0.0, "[]")


def test_zone_seasonality_is_weighted_by_mix_and_averages_one():
    factors = {"agriculture": AGRO / AGRO.mean(), "grocery": np.ones(12)}
    curve = zone_seasonality({"agriculture": 30.0, "grocery": 10.0}, factors)
    expected = 0.75 * AGRO / AGRO.mean() + 0.25
    np.testing.assert_allclose(curve, expected / expected.mean())
    assert curve.mean() == pytest.approx(1.0)
    np.testing.assert_allclose(zone_seasonality({}, factors), np.ones(12))


def test_business_type_without_series_counts_as_flat():
    summary, monthly = _tables()
    # en la sierra, el calzado no tiene serie en la fixture: aporta 1 en todos los meses
    sierra = monthly.loc[monthly["zone"] == "sierra", "factor"].to_numpy(dtype=float)
    expected = 0.4 * AGRO / AGRO.mean() + 0.6
    np.testing.assert_allclose(sierra, expected / expected.mean())
    row = summary.set_index("zone").loc["sierra"]
    assert row["main_business_type"] == "footwear"
    assert row["main_sector"] == "footwear"
    assert row["seasonal_amplitude"] == pytest.approx(sierra.max() - sierra.min())


@pytest.mark.parametrize(
    ("min_companies", "reliable"),
    [(30, {"valle": True, "sierra": False, "vacia": False}), (5, {"valle": True, "sierra": True})],
)
def test_reliability_threshold_counts_identified_companies(min_companies, reliable):
    summary, _ = _tables(min_companies)
    flags = dict(zip(summary["zone"], summary["reliable"], strict=True))
    for zone, expected in reliable.items():
        assert flags[zone] is expected


def test_every_catalog_zone_has_a_row_and_twelve_months():
    summary, monthly = _tables()
    assert summary["zone"].tolist() == ["valle", "sierra", "vacia"]
    assert monthly.groupby("zone").size().to_dict() == {"sierra": 12, "vacia": 12, "valle": 12}
    vacia = summary.set_index("zone").loc["vacia"]
    assert vacia["identified_companies"] == 0
    assert vacia["seasonal_amplitude"] == 0.0
    valle = summary.set_index("zone").loc["valle"]
    assert valle["total_companies"] == 540
    assert valle["identified_companies"] == 40


def test_build_reads_inputs_and_adds_source(tmp_path):
    processed = tmp_path / "processed"
    processed.mkdir()
    companies = _companies().assign(downloaded_on="2026-12-03")
    companies.to_parquet(processed / "sunat_companies.parquet")
    pd.DataFrame({"id": list(SECTOR_OF), "bcrp_sector": list(SECTOR_OF.values())}).to_parquet(
        processed / "business_types.parquet"
    )
    _seasonality().to_parquet(processed / "sector_seasonality.parquet")
    pd.DataFrame({"id": ["valle", "sierra"]}).to_parquet(processed / "zones.parquet")
    summary, monthly = build(tmp_path)
    assert len(summary) == 2
    assert len(monthly) == 24
    assert set(summary["downloaded_on"]) == {"2026-12-03"}
    assert summary["source"].str.contains("SUNAT").all()


def test_build_needs_the_registry(tmp_path):
    with pytest.raises(SystemExit, match="sunat_companies"):
        build(tmp_path)
