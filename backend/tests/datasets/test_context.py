import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.config import get_settings
from app.datasets.context import DEFAULT_EXPOSURE, DEFAULT_SHOCK, load_data
from app.domain.contract import SCENARIOS, ClientProfile, LoanRequest, Parameters
from app.domain.engine import generate_schedules
from app.domain.simulation import SIGMA_MONTH, SIGMA_YEAR

REAL_DATA = Path(__file__).resolve().parents[2] / "data"


def _write(data_dir: Path, name: str, rows: list[dict[str, object]], where: str = "processed"):
    folder = data_dir / where
    folder.mkdir(parents=True, exist_ok=True)
    if where == "fallback":
        (folder / f"{name}.json").write_text(json.dumps(rows))
    else:
        pd.DataFrame(rows).to_parquet(folder / f"{name}.parquet")


def _catalog(data_dir: Path, where: str = "processed") -> None:
    _write(
        data_dir,
        "business_types",
        [
            {"id": "footwear", "name": "Calzado", "bcrp_sector": "footwear"},
            {"id": "bakery", "name": "Panadería", "bcrp_sector": "bakery"},
        ],
        where,
    )
    _write(
        data_dir,
        "zones",
        [
            {
                "id": "el_porvenir",
                "name": "El Porvenir",
                "province": "Trujillo",
                "region": "La Libertad",
                "lon": -79.0,
                "lat": -8.08,
                "active_companies": 2131,
            },
            {
                "id": "huanchaco",
                "name": "Huanchaco",
                "province": "Trujillo",
                "region": "La Libertad",
                "lon": -79.1,
                "lat": -8.07,
                "active_companies": 900,
            },
        ],
        where,
    )


def _parameters() -> Parameters:
    s = get_settings()
    return Parameters(
        s.late_epsilon, s.surplus_alpha, s.capacity_beta, s.zone_alert_threshold,
        s.total_cost_cap, s.seed,
    )  # fmt: skip


def test_without_catalog_uses_demo(tmp_path):
    data = load_data(tmp_path)
    assert data.is_demo
    assert any("demostración" in n for n in data.notices)


def test_real_catalog_with_defaults_is_complete_and_warns(tmp_path):
    _catalog(tmp_path)
    data = load_data(tmp_path)
    ctx = data.context
    assert not data.is_demo
    assert set(ctx.seasonality) == {"footwear", "bakery"}
    assert set(ctx.zone_exposure) == {"el_porvenir", "huanchaco"}
    assert all(v == DEFAULT_EXPOSURE for v in ctx.zone_exposure.values())
    assert set(ctx.shock) == set(SCENARIOS)
    assert all(np.allclose(f, 1.0) for f in ctx.seasonality.values())  # sin series: plana
    assert len(data.notices) == 1
    assert "Supuestos" in data.notices[0]


def test_reads_each_etl_table(tmp_path):
    _catalog(tmp_path)
    pattern = [1.2, 1.1, 1.0, 0.9, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.1, 1.3]
    _write(
        tmp_path,
        "sector_seasonality",
        [{"sector": "footwear", "month": m + 1, "factor": f} for m, f in enumerate(pattern)],
    )
    _write(
        tmp_path,
        "shock",
        [{"scenario": "strong_nino", "sector": "footwear", "drop": 0.42}],
    )
    _write(
        tmp_path,
        "base_probabilities",
        [
            {"scenario": s, "probability": p}
            for s, p in zip(SCENARIOS, [0.6, 0.3, 0.07, 0.03], strict=True)
        ],
    )
    _write(
        tmp_path,
        "enfen_adjustment",
        [{"status": "alert", "scenario": "extreme_nino", "multiplier": 4.0}],
    )
    _write(tmp_path, "zone_exposure", [{"zone": "el_porvenir", "exposure": 0.8}])
    ctx = load_data(tmp_path).context

    np.testing.assert_allclose(ctx.seasonality["footwear"].mean(), 1.0)
    assert ctx.seasonality["footwear"][11] > ctx.seasonality["footwear"][6]
    assert ctx.shock["strong_nino"]["footwear"] == 0.42
    assert ctx.shock["strong_nino"]["bakery"] == 0.35  # sin dato: supuesto por defecto
    assert ctx.base_probabilities["heavy_rains"] == 0.3
    assert ctx.enfen_adjustment["alert"]["extreme_nino"] == 4.0
    assert ctx.enfen_adjustment["alert"]["normal"] == 1.0
    assert ctx.zone_exposure == {"el_porvenir": 0.8, "huanchaco": DEFAULT_EXPOSURE}
    assert ctx.zone_monthly_risk["el_porvenir"][1] > ctx.zone_monthly_risk["el_porvenir"][7]


def test_non_monotone_shock_table_is_raised_and_warned(tmp_path, caplog):
    _catalog(tmp_path)
    rows = [
        {"scenario": sc, "sector": "footwear", "drop": d}
        for sc, d in [("heavy_rains", 0.2), ("strong_nino", 0.0), ("extreme_nino", 0.1)]
    ]
    rows.append({"scenario": "heavy_rains", "sector": "bakery", "drop": 0.1})
    rows.append({"scenario": "extreme_nino", "sector": "bakery", "drop": 0.3})
    _write(tmp_path, "shock", rows)
    with caplog.at_level("WARNING"):
        data = load_data(tmp_path)
    shock = data.context.shock
    assert [shock[s]["footwear"] for s in SCENARIOS] == [
        DEFAULT_SHOCK["normal"],
        0.2,
        0.2,
        0.2,
    ]
    assert shock["extreme_nino"]["bakery"] == 0.3  # ya crecía: no se toca
    assert any("footwear/strong_nino" in n and "shock" in n for n in data.notices)
    assert not any("bakery" in n for n in data.notices if "shock" in n)
    assert "shock" in caplog.text


def test_monotone_shock_table_raises_no_notice(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "shock",
        [{"scenario": "strong_nino", "sector": "footwear", "drop": 0.42}],
    )
    assert not any("shock" in n for n in load_data(tmp_path).notices)


def test_real_fallback_shock_never_decreases_with_severity():
    ctx = load_data(REAL_DATA).context
    for giro in ctx.shock["normal"]:
        drops = [ctx.shock[s][giro] for s in SCENARIOS]
        assert drops == sorted(drops), giro


def test_uses_versioned_fallback_when_processed_is_missing(tmp_path):
    _catalog(tmp_path, where="fallback")
    data = load_data(tmp_path)
    assert not data.is_demo
    assert {z.id for z in data.zones} == {"el_porvenir", "huanchaco"}


def test_engine_runs_for_every_business_type_and_zone(tmp_path):
    _catalog(tmp_path)
    data = load_data(tmp_path)
    profile = ClientProfile([1, 2, 12], [6, 7, 8], [], 6000.0, 2500.0)
    for t in data.business_types:
        for z in data.zones:
            req = LoanRequest(t.id, z.id, 10_000.0, 12, 0.35, date(2027, 1, 1), profile)
            result = generate_schedules(req, "watch", data.context, _parameters())
            assert len(result.schedules) == 3


def test_supplier_table_without_file_keeps_identity(tmp_path):
    _catalog(tmp_path)
    data = load_data(tmp_path)
    assert data.context.supplier_business_type == {"footwear": "footwear", "bakery": "bakery"}
    assert "propio proveedor" in data.notices[0]


def test_reads_supplier_table_from_fallback(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "supplier_business_types",
        [{"business_type": "footwear", "supplier_business_type": "bakery"}],
        where="fallback",
    )
    data = load_data(tmp_path)
    assert data.context.supplier_business_type == {"footwear": "bakery", "bakery": "bakery"}
    assert not any("proveedor" in n for n in data.notices)


def test_invalid_supplier_rows_are_skipped_and_warned(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "supplier_business_types",
        [
            {"business_type": "footwear", "supplier_business_type": "leather"},  # no existe
            {"business_type": "pottery", "supplier_business_type": "bakery"},  # no existe
            {"business_type": "bakery", "supplier_business_type": "footwear"},
            {"business_type": "bakery", "supplier_business_type": "bakery"},  # repetido
        ],
    )
    data = load_data(tmp_path)
    assert data.context.supplier_business_type == {"footwear": "footwear", "bakery": "footwear"}
    warning = next(n for n in data.notices if "tabla de proveedores" in n)
    assert "3 filas inválidas" in warning
    assert "pottery ← bakery" in warning


def test_supplier_table_without_columns_is_warned(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "supplier_business_types", [{"giro": "footwear"}])
    data = load_data(tmp_path)
    assert data.context.supplier_business_type == {"footwear": "footwear", "bakery": "bakery"}
    assert any("no tiene las columnas" in n for n in data.notices)


def test_real_fallback_links_footwear_to_leather():
    data = load_data(REAL_DATA)
    assert data.context.supplier_business_type["footwear"] == "leather"
    assert set(data.context.supplier_business_type) == {t.id for t in data.business_types}
    assert not any("tabla de proveedores" in n for n in data.notices)


@pytest.mark.skipif(
    not (REAL_DATA / "processed" / "business_types.parquet").is_file(),
    reason="sin catálogo SUNAT procesado (corre scripts/sunat_registry.py)",
)
def test_real_data_covers_every_business_type_and_zone():
    data = load_data(REAL_DATA)
    ctx = data.context
    assert not data.is_demo
    for t in data.business_types:
        assert t.id in ctx.seasonality
        assert ctx.seasonality[t.id].shape == (12,)
        assert all(t.id in ctx.shock[s] for s in SCENARIOS)
    for z in data.zones:
        assert 0.0 <= ctx.zone_exposure[z.id] <= 1.0
        assert ctx.zone_monthly_risk[z.id].shape == (12,)


# ---------------------------------------------------------------------------------
# Temporada y volatilidad bayesianas (scripts/bayes_seasonality.py)
# ---------------------------------------------------------------------------------

CLASSIC = [1.2, 1.1, 1.0, 0.9, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.1, 1.3]
BAYES = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]


def _factors(sector: str, values: list[float]) -> list[dict[str, object]]:
    return [{"sector": sector, "month": m + 1, "factor": v} for m, v in enumerate(values)]


def test_bayesian_seasonality_is_the_main_source(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "sector_seasonality", _factors("footwear", CLASSIC))
    bayes = [1.4, 1.2, 1.0, 0.9, 0.8, 0.7, 0.7, 0.8, 0.9, 1.0, 1.1, 1.5]
    _write(tmp_path, "sector_seasonality_bayes", _factors("footwear", bayes))
    seasonality = load_data(tmp_path).context.seasonality["footwear"]
    np.testing.assert_allclose(seasonality, np.array(bayes) / np.mean(bayes))


def test_sector_missing_in_bayesian_table_uses_the_classic_one(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "sector_seasonality", _factors("footwear", CLASSIC))
    _write(tmp_path, "sector_seasonality", _factors("bakery", CLASSIC))
    _write(tmp_path, "sector_seasonality_bayes", _factors("footwear", BAYES))
    data = load_data(tmp_path)
    assert np.allclose(data.context.seasonality["footwear"], 1.0)
    assert not np.allclose(data.context.seasonality["bakery"], 1.0)


def test_invalid_bayesian_seasonality_falls_back_to_the_classic_one(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "sector_seasonality", _factors("footwear", CLASSIC))
    _write(tmp_path, "sector_seasonality_bayes", _factors("footwear", [-1.0, *CLASSIC[1:]]))
    data = load_data(tmp_path)
    np.testing.assert_allclose(
        data.context.seasonality["footwear"], np.array(CLASSIC) / np.mean(CLASSIC)
    )
    assert "sector_seasonality_bayes" in " ".join(data.notices)


def test_reads_income_volatility_by_business_type(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [{"sector": "footwear", "sigma_month": 0.3, "sigma_year": 0.04}],
    )
    data = load_data(tmp_path)
    assert data.context.income_volatility == {"footwear": (SIGMA_MONTH, SIGMA_YEAR)}
    assert not any("sector_income_volatility" in n for n in data.notices)


def test_income_volatility_from_the_versioned_fallback(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [{"sector": "bakery", "sigma_month": 0.05, "sigma_year": 0.01}],
        where="fallback",
    )
    assert load_data(tmp_path).context.income_volatility == {"bakery": (SIGMA_MONTH, SIGMA_YEAR)}


def test_without_income_volatility_table_the_dict_is_empty_and_not_warned(tmp_path):
    _catalog(tmp_path)
    data = load_data(tmp_path)
    assert data.context.income_volatility == {}
    assert not any("volatilidad" in n or "income_volatility" in n for n in data.notices)


@pytest.mark.parametrize(
    ("sigma_month", "sigma_year"),
    [
        (0.0, 0.05),
        (-0.1, 0.05),
        (0.1, 0.0),
        (1.0, 0.05),
        (0.1, 2.5),
        (float("nan"), 0.05),
        (0.1, float("inf")),
        ("alto", 0.05),
        (None, 0.05),
    ],
)
def test_invalid_income_volatility_rows_are_dropped_and_warned(tmp_path, sigma_month, sigma_year):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [
            {"sector": "footwear", "sigma_month": sigma_month, "sigma_year": sigma_year},
            {"sector": "bakery", "sigma_month": 0.05, "sigma_year": 0.01},
        ],
        where="fallback",  # el JSON admite texto y nulos en una columna numérica
    )
    data = load_data(tmp_path)
    assert data.context.income_volatility == {"bakery": (SIGMA_MONTH, SIGMA_YEAR)}
    assert "sector_income_volatility" in " ".join(data.notices)


def test_repeated_income_volatility_sector_keeps_the_first_row(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [
            {"sector": "footwear", "sigma_month": 0.3, "sigma_year": 0.04},
            {"sector": "footwear", "sigma_month": 0.5, "sigma_year": 0.09},
        ],
    )
    data = load_data(tmp_path)
    assert data.context.income_volatility == {"footwear": (SIGMA_MONTH, SIGMA_YEAR)}
    assert "repetidas" in " ".join(data.notices)


def test_income_volatility_without_columns_is_not_used(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "sector_income_volatility", [{"sector": "footwear", "x": 1}])
    data = load_data(tmp_path)
    assert data.context.income_volatility == {}
    assert "sector_income_volatility" in " ".join(data.notices)


def test_income_volatility_is_relative_between_sectors(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [
            {"sector": "footwear", "sigma_month": 0.3, "sigma_year": 0.04},
            {"sector": "bakery", "sigma_month": 0.1, "sigma_year": 0.04},
        ],
    )
    vol = load_data(tmp_path).context.income_volatility
    assert vol["footwear"] == pytest.approx((1.5 * SIGMA_MONTH, SIGMA_YEAR))
    assert vol["bakery"] == pytest.approx((0.5 * SIGMA_MONTH, SIGMA_YEAR))


def test_relative_income_volatility_is_bounded(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "sector_income_volatility",
        [
            {"sector": "footwear", "sigma_month": 0.9, "sigma_year": 0.9},
            {"sector": "bakery", "sigma_month": 0.1, "sigma_year": 0.1},
            {"sector": "otro", "sigma_month": 0.05, "sigma_year": 0.05},  # cuenta en el promedio
        ],
    )
    vol = load_data(tmp_path).context.income_volatility
    assert vol["footwear"] == pytest.approx((2.0 * SIGMA_MONTH, 2.0 * SIGMA_YEAR))
    assert vol["bakery"] == pytest.approx((0.5 * SIGMA_MONTH, 0.5 * SIGMA_YEAR))
