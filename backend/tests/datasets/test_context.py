import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.config import get_settings
from app.datasets.context import DEFAULT_EXPOSURE, load_data
from app.domain.contract import SCENARIOS, ClientProfile, LoanRequest, Parameters
from app.domain.engine import generate_schedules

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
