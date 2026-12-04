"""Archivos de datos rotos al arrancar: la API nunca deja de arrancar (regla 9).

Cada caso arma un `data_dir` temporal con una tabla corrupta (JSON inválido, columnas
faltantes, NaN, infinitos, negativos, fuera de rango, repetidos, ids vacíos) y revisa que el
cargador caiga al respaldo, al supuesto por defecto o a la demostración, con un aviso.
"""

import json
import logging
import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.datasets.context import DEFAULT_EXPOSURE, DEFAULT_SHOCK, LoadedData, load_data
from app.datasets.demo import BASE_PROBABILITIES
from app.datasets.enfen_status import INVALID_DB_NOTICE, load_enfen_store, read_fallback_status
from app.datasets.portfolio import INVALID_NOTICE, PARQUET_NAME, load_portfolio, loan_problem
from app.datasets.zone_activity import FLAT, load_zone_activity
from app.db.enfen import CurrentEnfenStatus
from app.domain.contract import SCENARIOS, ClientProfile, LoanRequest, Parameters
from app.domain.engine import generate_schedules
from app.main import create_app
from tests.api.conftest import offline_settings

TYPES = [
    {"id": "footwear", "name": "Calzado", "bcrp_sector": "footwear"},
    {"id": "bakery", "name": "Panadería", "bcrp_sector": "bakery"},
]
ZONES = [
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
]
PATTERN = [1.2, 1.1, 1.0, 0.9, 0.9, 0.8, 0.8, 0.9, 1.0, 1.0, 1.1, 1.3]
PARAMETERS = Parameters(0.10, 0.60, 0.30, 0.30, 0.05, 2026, n_paths=200)


def _write(data_dir: Path, name: str, content: object, where: str = "fallback") -> Path:
    """Escribe una tabla: lista de filas → JSON o Parquet; str/bytes → tal cual."""
    folder = data_dir / where
    folder.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path = folder / f"{name}.parquet"
        path.write_bytes(content)
    elif isinstance(content, str):
        path = folder / f"{name}.json"
        path.write_text(content, encoding="utf-8")
    elif where == "processed":
        path = folder / f"{name}.parquet"
        pd.DataFrame(content).to_parquet(path)
    else:
        path = folder / f"{name}.json"
        path.write_text(json.dumps(content), encoding="utf-8")
    return path


def _catalog(data_dir: Path) -> None:
    _write(data_dir, "business_types", TYPES)
    _write(data_dir, "zones", ZONES)


def _season(sector: str = "footwear", factors: Sequence[object] | None = None) -> list[dict]:
    return [
        {"sector": sector, "month": m + 1, "factor": f} for m, f in enumerate(factors or PATTERN)
    ]


def assert_usable(data: LoadedData) -> None:
    """El contexto cumple lo que el motor supone, venga de donde venga."""
    ctx = data.context
    type_ids = {t.id for t in data.business_types}
    zone_ids = {z.id for z in data.zones}
    assert type_ids
    assert zone_ids
    assert "" not in type_ids
    assert "" not in zone_ids
    assert len(type_ids) == len(data.business_types)  # sin ids repetidos
    assert len(zone_ids) == len(data.zones)
    for t in type_ids:
        f = ctx.seasonality[t]
        assert f.shape == (12,)
        assert np.all(np.isfinite(f))
        assert np.all(f > 0)
        assert f.mean() == pytest.approx(1.0)
        for s in SCENARIOS:
            assert 0.0 <= ctx.shock[s][t] <= 1.0
    for z in data.zones:
        assert 0.0 <= z.exposure <= 1.0
        assert 0.0 <= ctx.zone_exposure[z.id] <= 1.0
        assert math.isfinite(z.lon)
        assert math.isfinite(z.lat)
        assert z.active_companies >= 0
        risk = ctx.zone_monthly_risk[z.id]
        assert risk.shape == (12,)
        assert np.all((risk >= 0) & (risk <= 1))
    probs = ctx.base_probabilities
    assert set(probs) == set(SCENARIOS)
    assert all(math.isfinite(p) and p >= 0 for p in probs.values())
    for status in ("inactive", "watch", "alert"):
        adj = ctx.enfen_adjustment[status]
        assert all(math.isfinite(m) and m >= 0 for m in adj.values())
        assert sum(probs[s] * adj[s] for s in SCENARIOS) > 0


def assert_engine_runs(data: LoadedData) -> None:
    profile = ClientProfile([1, 2, 12], [6, 7, 8], [], 6000.0, 2500.0)
    t, z = data.business_types[0], data.zones[0]
    req = LoanRequest(t.id, z.id, 10_000.0, 12, 0.35, date(2027, 1, 1), profile)
    for status in ("inactive", "watch", "alert"):
        result = generate_schedules(req, status, data.context, PARAMETERS)
        assert len(result.schedules) == 3


def _problems(data: LoadedData) -> str:
    return " ".join(data.notices)


# ---------------------------------------------------------------------------------
# Catálogo de giros y zonas
# ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content"),
    [
        pytest.param("business_types", "{no es json", id="giros-json-invalido"),
        pytest.param("business_types", "null", id="giros-null"),
        pytest.param("business_types", "[]", id="giros-vacio"),
        pytest.param("business_types", '{"a": 1}', id="giros-objeto"),
        pytest.param("business_types", [{"name": "x", "bcrp_sector": "y"}], id="giros-sin-id"),
        pytest.param(
            "business_types", [{"id": "", "name": "x", "bcrp_sector": "y"}], id="id-vacio"
        ),
        pytest.param(
            "business_types", [{"id": None, "name": "x", "bcrp_sector": "y"}], id="id-null"
        ),
        pytest.param(
            "business_types", [{"id": "  ", "name": "x", "bcrp_sector": "y"}], id="id-blanco"
        ),
        pytest.param("zones", "[1, 2, 3]", id="zonas-numeros"),
        pytest.param(
            "zones", [{k: v for k, v in ZONES[0].items() if k != "lon"}], id="zona-sin-lon"
        ),
        pytest.param("zones", [{**ZONES[0], "lat": "abc"}], id="lat-texto"),
        pytest.param("zones", [{**ZONES[0], "lat": 500}], id="lat-fuera-de-rango"),
        pytest.param("zones", [{**ZONES[0], "id": ""}], id="zona-id-vacio"),
    ],
)
def test_unusable_catalog_falls_back_to_demo_with_notice(tmp_path, name, content):
    _catalog(tmp_path)
    _write(tmp_path, name, content)
    data = load_data(tmp_path)
    assert data.is_demo
    assert_usable(data)


def test_catalog_problems_are_reported_in_the_demo_notices(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "zones", [{**ZONES[0], "lat": "abc"}])
    data = load_data(tmp_path)
    assert data.is_demo
    assert "zones" in _problems(data)


def test_bad_rows_are_dropped_and_good_rows_kept(tmp_path, caplog):
    _write(
        tmp_path,
        "business_types",
        [
            *TYPES,
            {"id": "", "name": "Sin id", "bcrp_sector": "x"},
            {"id": "footwear", "name": "Repetido", "bcrp_sector": "otro"},
        ],
    )
    _write(
        tmp_path,
        "zones",
        [
            *ZONES,
            {**ZONES[0], "id": "zona_rota", "lon": float("nan")},
            {**ZONES[0], "name": "Repetida"},
            {**ZONES[1], "id": "sin_empresas", "active_companies": None},
            {**ZONES[1], "id": "empresas_negativas", "active_companies": -5},
        ],
    )
    with caplog.at_level(logging.WARNING):
        data = load_data(tmp_path)
    assert not data.is_demo
    assert [t.id for t in data.business_types] == ["footwear", "bakery"]
    assert data.business_types[0].name == "Calzado"  # se queda la primera
    zones = {z.id: z for z in data.zones}
    assert set(zones) == {"el_porvenir", "huanchaco", "sin_empresas", "empresas_negativas"}
    assert zones["el_porvenir"].name == "El Porvenir"
    assert zones["sin_empresas"].active_companies == 0
    assert zones["empresas_negativas"].active_companies == 0
    problems = _problems(data)
    assert "business_types" in problems
    assert "zones" in problems
    assert "repetidas" in problems
    assert any("zones" in r.getMessage() for r in caplog.records)
    assert_usable(data)
    assert_engine_runs(data)


def test_zones_without_active_companies_column_count_zero(tmp_path):
    _write(tmp_path, "business_types", TYPES)
    _write(
        tmp_path, "zones", [{k: v for k, v in z.items() if k != "active_companies"} for z in ZONES]
    )
    data = load_data(tmp_path)
    assert not data.is_demo
    assert all(z.active_companies == 0 for z in data.zones)


def test_corrupt_processed_table_falls_back_to_the_versioned_copy(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "zones", b"PAR1 esto no es un parquet", where="processed")
    data = load_data(tmp_path)
    assert not data.is_demo
    assert {z.id for z in data.zones} == {"el_porvenir", "huanchaco"}
    assert "processed/zones.parquet" in _problems(data)


# ---------------------------------------------------------------------------------
# Tablas del contexto
# ---------------------------------------------------------------------------------


BROKEN_TABLES = [
    ("sector_seasonality", "{"),
    ("sector_seasonality", [{"x": 1}]),
    ("sector_seasonality", _season(factors=[math.nan, *PATTERN[1:]])),
    ("sector_seasonality", _season(factors=[-1.0, *PATTERN[1:]])),
    ("sector_seasonality", _season(factors=[0.0, *PATTERN[1:]])),
    ("sector_seasonality", _season(factors=PATTERN[:11])),  # 11 meses
    ("sector_seasonality", [*_season(), {"sector": "footwear", "month": 13, "factor": 1.0}]),
    ("sector_seasonality", [*_season()[:11], {"sector": "footwear", "month": 1, "factor": 2.0}]),
    ("sector_seasonality", _season(factors=[1e308] * 12)),  # el promedio desborda
    ("sector_seasonality", _season(factors=["alto"] * 12)),
    ("shock", [{"x": 1}]),
    ("shock", "[]"),
    ("shock", [{"scenario": "normal", "sector": "footwear", "drop": "mucho"}]),
    ("shock", [{"scenario": "strong_nino", "sector": "footwear", "drop": 1.7}]),
    ("shock", [{"scenario": "strong_nino", "sector": "footwear", "drop": -0.3}]),
    ("shock", [{"scenario": "apocalipsis", "sector": "footwear", "drop": 0.5}]),
    ("base_probabilities", [{"x": 1}]),
    ("base_probabilities", [{"scenario": "normal", "probability": "x"}]),
    ("base_probabilities", [{"scenario": s, "probability": 0.0} for s in SCENARIOS]),
    ("base_probabilities", [{"scenario": s, "probability": -0.25} for s in SCENARIOS]),
    ("base_probabilities", [{"scenario": s, "probability": 2.0} for s in SCENARIOS]),
    ("base_probabilities", [{"scenario": "normal", "probability": 1.0}]),  # faltan escenarios
    ("enfen_adjustment", [{"x": 1}]),
    ("enfen_adjustment", [{"status": "panico", "scenario": "normal", "multiplier": 2.0}]),
    ("enfen_adjustment", [{"status": "alert", "scenario": "normal", "multiplier": -1.0}]),
    (
        "enfen_adjustment",
        [{"status": "alert", "scenario": s, "multiplier": 0.0} for s in SCENARIOS],
    ),
    ("enfen_adjustment", [{"status": "alert", "scenario": "normal", "multiplier": "inf"}]),
    ("zone_exposure", [{"x": 1}]),
    ("zone_exposure", [{"zone": "el_porvenir", "exposure": "alto"}]),
    ("zone_exposure", [{"zone": "el_porvenir", "exposure": 1.5}]),
    ("zone_exposure", [{"zone": "el_porvenir", "exposure": -0.2}]),
    ("zone_exposure", [{"zone": "el_porvenir", "exposure": None}]),
    ("zone_monthly_risk", [{"x": 1}]),
    ("zone_monthly_risk", [{"zone": "el_porvenir", "month": m, "risk": "x"} for m in range(1, 13)]),
    ("zone_monthly_risk", [{"zone": "el_porvenir", "month": m, "risk": 3.0} for m in range(1, 13)]),
    ("zone_monthly_risk", [{"zone": "el_porvenir", "month": m, "risk": 0.1} for m in range(1, 12)]),
    ("supplier_business_types", "no es json"),
    ("supplier_business_types", [{"business_type": None, "supplier_business_type": None}]),
]


@pytest.mark.parametrize(("name", "content"), BROKEN_TABLES)
def test_broken_context_table_never_breaks_loading(tmp_path, name, content):
    _catalog(tmp_path)
    _write(tmp_path, name, content)
    data = load_data(tmp_path)
    assert not data.is_demo
    assert data.notices  # siempre hay un aviso: supuesto o problema
    assert_usable(data)


@pytest.mark.parametrize(("name", "content"), BROKEN_TABLES[::4])
def test_engine_runs_with_broken_context_tables(tmp_path, name, content):
    _catalog(tmp_path)
    _write(tmp_path, name, content)
    assert_engine_runs(load_data(tmp_path))


def test_nan_and_inf_in_parquet_are_dropped(tmp_path):
    _catalog(tmp_path)
    rows = _season(factors=[math.inf, *PATTERN[1:]]) + _season("bakery")
    _write(tmp_path, "sector_seasonality", rows, where="processed")
    _write(
        tmp_path,
        "zone_exposure",
        [{"zone": "el_porvenir", "exposure": math.nan}, {"zone": "huanchaco", "exposure": 0.9}],
        where="processed",
    )
    data = load_data(tmp_path)
    assert np.allclose(data.context.seasonality["footwear"], 1.0)  # sin serie válida: plana
    assert data.context.seasonality["bakery"].mean() == pytest.approx(1.0)
    assert not np.allclose(data.context.seasonality["bakery"], 1.0)
    assert data.context.zone_exposure == {"el_porvenir": DEFAULT_EXPOSURE, "huanchaco": 0.9}
    assert "sector_seasonality" in _problems(data)
    assert "zone_exposure" in _problems(data)


def test_seasonality_that_does_not_average_one_is_normalized(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "sector_seasonality", _season(factors=[f * 37 for f in PATTERN]))
    f = load_data(tmp_path).context.seasonality["footwear"]
    assert f.mean() == pytest.approx(1.0)
    assert np.allclose(f, np.array(PATTERN) / np.mean(PATTERN))


def test_out_of_range_exposure_uses_the_default_and_warns(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "zone_exposure",
        [{"zone": "el_porvenir", "exposure": 1.5}, {"zone": "huanchaco", "exposure": 0.4}],
    )
    data = load_data(tmp_path)
    assert data.context.zone_exposure == {"el_porvenir": DEFAULT_EXPOSURE, "huanchaco": 0.4}
    assert "fuera de rango" in _problems(data)


def test_rounding_error_at_the_edge_is_clamped_not_dropped(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "zone_exposure",
        [
            {"zone": "el_porvenir", "exposure": 1.0 + 1e-12},
            {"zone": "huanchaco", "exposure": -1e-12},
        ],
    )
    data = load_data(tmp_path)
    assert data.context.zone_exposure == {"el_porvenir": 1.0, "huanchaco": 0.0}
    assert "fuera de rango" not in _problems(data)


def test_duplicate_rows_keep_the_first(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "shock",
        [
            {"scenario": "strong_nino", "sector": "footwear", "drop": 0.4},
            {"scenario": "strong_nino", "sector": "footwear", "drop": 0.9},
        ],
    )
    data = load_data(tmp_path)
    assert data.context.shock["strong_nino"]["footwear"] == 0.4
    assert data.context.shock["strong_nino"]["bakery"] == DEFAULT_SHOCK["strong_nino"]
    assert "repetidas" in _problems(data)


def test_invalid_probabilities_use_demo_ones(tmp_path):
    _catalog(tmp_path)
    _write(tmp_path, "base_probabilities", [{"scenario": s, "probability": 0.0} for s in SCENARIOS])
    data = load_data(tmp_path)
    assert data.context.base_probabilities == BASE_PROBABILITIES
    assert "base_probabilities" in _problems(data)


def test_zero_enfen_multipliers_are_reset_so_the_engine_still_works(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "enfen_adjustment",
        [{"status": "alert", "scenario": s, "multiplier": 0.0} for s in SCENARIOS],
    )
    data = load_data(tmp_path)
    assert data.context.enfen_adjustment["alert"] == dict.fromkeys(SCENARIOS, 1.0)
    assert "alert" in _problems(data)


def test_unknown_enfen_status_rows_are_ignored(tmp_path):
    _catalog(tmp_path)
    _write(
        tmp_path,
        "enfen_adjustment",
        [{"status": "panico", "scenario": "normal", "multiplier": 9.0}],
    )
    data = load_data(tmp_path)
    assert set(data.context.enfen_adjustment) == {"inactive", "watch", "alert"}


def test_load_data_never_raises_even_if_a_reader_explodes(tmp_path, monkeypatch):
    """Última red: un error que la validación no previó cae a la demostración."""
    _catalog(tmp_path)

    def explode(*_args: object, **_kwargs: object) -> object:
        raise KeyError("columna inesperada")

    monkeypatch.setattr("app.datasets.context._shock", explode)
    data = load_data(tmp_path)
    assert data.is_demo
    assert "No se pudieron leer" in _problems(data)


# ---------------------------------------------------------------------------------
# Actividad de las zonas
# ---------------------------------------------------------------------------------


def _activity(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "zone": "viru",
        "main_business_type": "agriculture",
        "main_share": 0.6,
        "main_sector": "agriculture",
        "top3": json.dumps([{"business_type": "agriculture", "share": 0.6}]),
        "hhi": 0.46,
        "identified_companies": 120,
        "reliable": True,
    }
    row.update(changes)
    return row


@pytest.mark.parametrize(
    "changes",
    [
        {"main_share": 1.5},
        {"main_share": -0.1},
        {"hhi": 2.0},
        {"identified_companies": -3},
        {"main_share": "mucho"},
        {"main_share": math.inf},
        {"zone": ""},
        {"zone": None},
    ],
)
def test_invalid_zone_activity_row_is_skipped(tmp_path, changes):
    _write(tmp_path, "zone_main_activity", [_activity(**changes), _activity(zone="huaso")])
    activity = load_zone_activity(tmp_path)
    assert set(activity) == {"huaso"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, True),
        (False, False),
        ("false", False),
        ("no", False),
        ("true", True),
        (1, True),
        (0, False),
        (None, False),
    ],
)
def test_reliable_flag_is_parsed_strictly(tmp_path, value, expected):
    _write(tmp_path, "zone_main_activity", [_activity(reliable=value)])
    assert load_zone_activity(tmp_path)["viru"].reliable is expected


@pytest.mark.parametrize(
    "top3",
    ["{no es json", "null", '"texto"', json.dumps([{"business_type": "x", "share": 9}]), "[1, 2]"],
)
def test_bad_top3_keeps_the_zone_with_an_empty_list(tmp_path, top3):
    _write(tmp_path, "zone_main_activity", [_activity(top3=top3)])
    viru = load_zone_activity(tmp_path)["viru"]
    assert viru.top3 == ()
    assert viru.main_business_type == "agriculture"


def test_duplicate_zone_activity_keeps_the_first(tmp_path):
    _write(tmp_path, "zone_main_activity", [_activity(), _activity(main_share=0.1)])
    assert load_zone_activity(tmp_path)["viru"].main_share == pytest.approx(0.6)


@pytest.mark.parametrize(
    "rows",
    [
        [{"zone": "viru", "month": m, "factor": math.nan} for m in range(1, 13)],
        [{"zone": "viru", "month": m, "factor": -1.0} for m in range(1, 13)],
        [{"zone": "viru", "month": m % 12 + 1, "factor": 1.0} for m in range(13)],  # 13 filas
        [{"zone": "viru", "month": 1, "factor": 1.0}] * 12,  # 12 eneros
        [{"x": 1}],
        "no es json",
    ],
)
def test_bad_zone_seasonality_leaves_the_zone_flat(tmp_path, rows):
    _write(tmp_path, "zone_main_activity", [_activity()])
    _write(tmp_path, "zone_activity_seasonality", rows)
    viru = load_zone_activity(tmp_path)["viru"]
    assert viru.seasonality == FLAT
    assert viru.seasonal_amplitude == 0.0


def test_zone_seasonality_is_normalized_and_finite(tmp_path):
    _write(tmp_path, "zone_main_activity", [_activity()])
    rows = [{"zone": "viru", "month": m + 1, "factor": f * 1000} for m, f in enumerate(PATTERN)]
    _write(tmp_path, "zone_activity_seasonality", rows)
    season = load_zone_activity(tmp_path)["viru"].seasonality
    assert sum(season) / 12 == pytest.approx(1.0)
    assert all(math.isfinite(f) and f > 0 for f in season)


# ---------------------------------------------------------------------------------
# Estado ENFEN de respaldo
# ---------------------------------------------------------------------------------

VALID_STATUS = {
    "status": "alert",
    "expected_magnitude": "strong",
    "source": "Comunicado de prueba",
    "issued_on": "2026-11-30",
}


@pytest.mark.parametrize(
    "content",
    [
        "",
        "{",
        "null",
        "[]",
        '"alert"',
        "42",
        json.dumps({**VALID_STATUS, "status": "panico"}),
        json.dumps({**VALID_STATUS, "status": ["alert"]}),
        json.dumps({**VALID_STATUS, "status": None}),
        json.dumps({**VALID_STATUS, "expected_magnitude": "apocalíptica"}),
        json.dumps({**VALID_STATUS, "expected_magnitude": 3}),
        json.dumps({**VALID_STATUS, "source": ""}),
        json.dumps({**VALID_STATUS, "source": None}),
        json.dumps({**VALID_STATUS, "source": {"a": 1}}),
        json.dumps({**VALID_STATUS, "issued_on": "2026-13-45"}),
        json.dumps({**VALID_STATUS, "issued_on": None}),
        json.dumps({**VALID_STATUS, "issued_on": 20261130}),
        json.dumps({k: v for k, v in VALID_STATUS.items() if k != "source"}),
    ],
)
def test_bad_enfen_bulletin_gives_none(tmp_path, content):
    path = tmp_path / "fallback" / "enfen_status.json"
    path.parent.mkdir()
    path.write_text(content, encoding="utf-8")
    assert read_fallback_status(tmp_path) is None


def test_enfen_bulletin_with_invalid_utf8_gives_none(tmp_path):
    path = tmp_path / "fallback" / "enfen_status.json"
    path.parent.mkdir()
    path.write_bytes(b'{"status": "\xff\xfe"}')
    assert read_fallback_status(tmp_path) is None


def test_valid_bulletin_without_magnitude_is_read(tmp_path):
    path = tmp_path / "fallback" / "enfen_status.json"
    path.parent.mkdir()
    path.write_text(json.dumps({**VALID_STATUS, "expected_magnitude": None}), encoding="utf-8")
    status = read_fallback_status(tmp_path)
    assert status is not None
    assert status.expected_magnitude is None


class _Connection:
    def __init__(self, row: CurrentEnfenStatus) -> None:
        self.row = row

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _Pool:
    def __init__(self, row: CurrentEnfenStatus) -> None:
        self.row = row

    def connection(self) -> _Connection:
        return _Connection(self.row)


def test_unknown_status_in_supabase_uses_the_fallback(monkeypatch):
    fallback = CurrentEnfenStatus("watch", None, "Respaldo", date(2026, 11, 1))
    weird = replace(fallback, status="panico", source="Supabase")
    monkeypatch.setattr("app.datasets.enfen_status.fetch_current", lambda conn: conn.row)
    store, notices = load_enfen_store(_Pool(weird), fallback)  # pyright: ignore[reportArgumentType]
    assert store.current() == fallback
    assert notices == [INVALID_DB_NOTICE]


# ---------------------------------------------------------------------------------
# Cartera guardada
# ---------------------------------------------------------------------------------

LOAN = LoanRequest(
    business_type="footwear",
    zone="el_porvenir",
    amount=12_000.0,
    term_months=12,
    annual_rate=0.35,
    start_month=date(2026, 6, 1),
    profile=ClientProfile([1, 2, 12], [6, 8, 9], [], 6_000.0, 2_500.0),
)


def _profile(**changes: object) -> LoanRequest:
    return replace(LOAN, profile=replace(LOAN.profile, **changes))


@pytest.mark.parametrize(
    "loan",
    [
        replace(LOAN, amount=0.0),
        replace(LOAN, amount=-100.0),
        replace(LOAN, amount=math.nan),
        replace(LOAN, amount=math.inf),
        replace(LOAN, amount=5_000_000.0),
        replace(LOAN, term_months=0),
        replace(LOAN, term_months=61),
        replace(LOAN, annual_rate=0.0),
        replace(LOAN, annual_rate=-0.1),
        replace(LOAN, annual_rate=35.0),  # en porcentaje, no en decimales
        replace(LOAN, annual_rate=math.nan),
        _profile(strong_months=[0]),
        _profile(weak_months=[13]),
        _profile(no_income_months=[3, 3]),
        _profile(strong_months=[6], weak_months=[6]),
        _profile(typical_monthly_income=0.0),
        _profile(typical_monthly_income=math.nan),
        _profile(fixed_expenses=-1.0),
        _profile(other_household_income=math.inf),
        _profile(other_debt_payments=-50.0),
    ],
)
def test_impossible_loans_are_flagged(loan):
    assert loan_problem(loan) is not None


def test_valid_loan_has_no_problem():
    assert loan_problem(LOAN) is None


@pytest.fixture
def real_catalog(tmp_path) -> LoadedData:
    _catalog(tmp_path)
    (tmp_path / "processed").mkdir(exist_ok=True)
    return load_data(tmp_path)


def test_impossible_loans_in_the_saved_portfolio_are_discarded_with_notice(tmp_path, real_catalog):
    from app.datasets.portfolio import to_record
    from app.db.portfolio import PortfolioLoanRow

    loans = [LOAN, replace(LOAN, amount=-1.0), _profile(strong_months=[13])]
    rows = [
        to_record(PortfolioLoanRow(id=f"00000000-0000-0000-0000-{i:012d}", loan=x, has_ruc=False))
        for i, x in enumerate(loans)
    ]
    pd.DataFrame(rows).to_parquet(tmp_path / "processed" / PARQUET_NAME)
    portfolio, notices = load_portfolio(None, tmp_path, real_catalog)
    assert portfolio == [LOAN]
    assert any(
        n == INVALID_NOTICE.format(k=2, origin=n.split("(")[1].split(")")[0]) for n in notices
    )


@pytest.mark.parametrize(
    "content",
    ["{", "null", '{"a": 1}', "[1, 2]", '[{"id": "x"}]', '[{"amount": "mucho"}]'],
)
def test_unreadable_portfolio_json_falls_back_to_memory_with_notice(
    tmp_path, real_catalog, content
):
    _write(tmp_path, "portfolio", content)
    portfolio, notices = load_portfolio(None, tmp_path, real_catalog)
    assert portfolio  # cartera en memoria
    joined = " ".join(notices)
    assert "en memoria" in joined
    if content != "null":
        assert "No se pudo leer la cartera portfolio.json" in joined


def test_corrupt_portfolio_parquet_is_warned(tmp_path, real_catalog):
    (tmp_path / "processed" / PARQUET_NAME).write_bytes(b"basura")
    _, notices = load_portfolio(None, tmp_path, real_catalog)
    assert any("portfolio.parquet" in n for n in notices)


# ---------------------------------------------------------------------------------
# La API arranca con cualquier basura en data/
# ---------------------------------------------------------------------------------

GARBAGE = [
    "business_types",
    "zones",
    "sector_seasonality",
    "sector_seasonality_bayes",
    "sector_income_volatility",
    "shock",
    "base_probabilities",
    "enfen_adjustment",
    "zone_exposure",
    "zone_monthly_risk",
    "supplier_business_types",
    "zone_main_activity",
    "zone_activity_seasonality",
    "portfolio",
    "enfen_status",
]


@pytest.mark.parametrize("garbage", ["{", "null", "[]", '[{"x": NaN}]', "\x00\x01"])
def test_api_starts_and_answers_with_garbage_everywhere(tmp_path, garbage):
    for name in GARBAGE:
        _write(tmp_path, name, garbage)
        _write(tmp_path, name, b"\x00basura", where="processed")
    settings = offline_settings().model_copy(update={"data_dir": tmp_path})
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        zones = client.get("/api/v1/catalogs/zones")
        assert zones.status_code == 200
        assert zones.json()
        assert client.get("/api/v1/enfen/status").status_code == 200
        assert client.get("/api/v1/planning/zones").status_code == 200


def test_api_starts_with_half_broken_real_catalog(tmp_path):
    _catalog(tmp_path)
    for name, content in BROKEN_TABLES[::3]:
        _write(tmp_path, name, content)
    _write(tmp_path, "zone_main_activity", [_activity(zone="el_porvenir", main_share=7)])
    _write(tmp_path, "portfolio", "[{]")
    settings = offline_settings().model_copy(update={"data_dir": tmp_path})
    with TestClient(create_app(settings)) as client:
        types = client.get("/api/v1/catalogs/business-types")
        assert types.status_code == 200
        assert {t["id"] for t in types.json()} == {"footwear", "bakery"}
        payload = {
            "business_type": "footwear",
            "zone": "el_porvenir",
            "amount": 10_000,
            "term_months": 12,
            "annual_rate": 0.35,
            "start_month": "2027-01",
            "profile": {
                "strong_months": [1, 2, 12],
                "weak_months": [6, 7],
                "no_income_months": [],
                "typical_monthly_income": 6000,
                "fixed_expenses": 2500,
            },
        }
        assert client.post("/api/v1/schedules", json=payload).status_code == 200
