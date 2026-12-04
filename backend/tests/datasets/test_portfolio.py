import json
import uuid
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.datasets.context import load_data
from app.datasets.demo import demo_portfolio
from app.datasets.portfolio import (
    DB_DOWN_NOTICE,
    JSON_NAME,
    PARQUET_NAME,
    load_portfolio,
    load_portfolio_entries,
    to_record,
)
from app.db.pool import Pool
from app.db.portfolio import PortfolioLoanRow
from app.domain.contract import ClientProfile, LoanRequest
from scripts.synthetic_portfolio import to_frame, write_json
from tests.datasets.test_context import _catalog

NO_DATA_DIR = Path(__file__).parent / "sin_datos"  # no existe a propósito

LOAN = LoanRequest(
    business_type="footwear",
    zone="el_porvenir",
    amount=12_000.0,
    term_months=12,
    annual_rate=0.35,
    start_month=date(2026, 6, 1),
    profile=ClientProfile(
        strong_months=[1, 2, 12],
        weak_months=[6, 8, 9],
        no_income_months=[],
        typical_monthly_income=6_000.0,
        fixed_expenses=2_500.0,
    ),
)


def _row(i: int, **changes: object) -> PortfolioLoanRow:
    return PortfolioLoanRow(
        id=f"00000000-0000-0000-0000-{i:012d}", loan=replace(LOAN, **changes), has_ruc=i % 2 == 0
    )


def _write_parquet(data_dir: Path, rows: list[PortfolioLoanRow]) -> None:
    to_frame(rows, None).to_parquet(data_dir / "processed" / PARQUET_NAME, index=False)


def _write_json(data_dir: Path, rows: list[PortfolioLoanRow]) -> None:
    (data_dir / "fallback").mkdir(parents=True, exist_ok=True)
    write_json(rows, data_dir / "fallback" / JSON_NAME, None)


@pytest.fixture
def real(tmp_path):
    _catalog(tmp_path)
    return tmp_path, load_data(tmp_path)


def test_demo_catalog_uses_the_demo_portfolio():
    data = load_data(NO_DATA_DIR)
    loans, notices = load_portfolio(None, NO_DATA_DIR, data)
    assert loans == demo_portfolio()
    assert any("Cartera de demostración" in n for n in notices)


def test_demo_catalog_ignores_a_saved_portfolio(tmp_path):
    _write_json(tmp_path, [_row(1)])  # giros y zonas reales, pero sin catálogo real
    data = load_data(tmp_path)
    assert data.is_demo
    loans, _ = load_portfolio(None, tmp_path, data)
    assert loans == demo_portfolio()


def test_parquet_comes_before_the_json(real):
    data_dir, data = real
    _write_parquet(data_dir, [_row(1), _row(2)])
    _write_json(data_dir, [_row(3)])
    loans, notices = load_portfolio(None, data_dir, data)
    assert len(loans) == 2
    assert "data/processed/portfolio.parquet" in notices[0]
    assert "sintética" in notices[0]


def test_json_when_there_is_no_parquet(real):
    data_dir, data = real
    _write_json(data_dir, [_row(3, zone="huanchaco", business_type="bakery")])
    loans, notices = load_portfolio(None, data_dir, data)
    assert [(loan.zone, loan.business_type) for loan in loans] == [("huanchaco", "bakery")]
    assert "data/fallback/portfolio.json" in notices[0]


def test_broken_parquet_falls_back_to_the_json(real):
    data_dir, data = real
    (data_dir / "processed" / PARQUET_NAME).write_text("no es un parquet")
    _write_json(data_dir, [_row(3)])
    loans, notices = load_portfolio(None, data_dir, data)
    assert len(loans) == 1
    assert "data/fallback/portfolio.json" in notices[0]


def test_in_memory_portfolio_when_nothing_is_saved(real):
    data_dir, data = real
    loans, notices = load_portfolio(None, data_dir, data)
    assert len(loans) == 150
    assert {loan.zone for loan in loans} <= {"el_porvenir", "huanchaco"}
    assert "en memoria" in notices[0]


def test_loans_outside_the_catalog_are_discarded(real):
    data_dir, data = real
    rows = [_row(1), _row(2, zone="atlantida"), _row(3, business_type="mining")]
    _write_parquet(data_dir, rows)
    loans, notices = load_portfolio(None, data_dir, data)
    assert loans == [rows[0].loan]
    assert any("Se descartaron 2 créditos" in n for n in notices)


def test_source_with_only_unknown_loans_is_skipped(real):
    data_dir, data = real
    _write_parquet(data_dir, [_row(1, zone="atlantida")])
    _write_json(data_dir, [_row(2)])
    loans, notices = load_portfolio(None, data_dir, data)
    assert len(loans) == 1
    assert "data/fallback/portfolio.json" in notices[0]
    assert any("Se descartaron 1 créditos" in n for n in notices)


def test_unreachable_database_falls_back_to_the_local_copy(real):
    data_dir, data = real
    _write_parquet(data_dir, [_row(1)])
    with Pool(
        "host=127.0.0.1 port=1 connect_timeout=1", min_size=1, timeout=0.5, open=False
    ) as pool:
        loans, notices = load_portfolio(pool, data_dir, data)
    assert len(loans) == 1
    assert DB_DOWN_NOTICE in notices


def test_record_round_trip_keeps_has_ruc():
    record = to_record(_row(2))
    assert record["has_ruc"] is True
    assert record["start_month"] == "2026-06-01"


def test_file_ids_are_kept(real):
    data_dir, data = real
    rows = [_row(1), _row(2, zone="huanchaco"), _row(3, zone="atlantida")]
    _write_json(data_dir, rows)
    entries, _ = load_portfolio_entries(None, data_dir, data)
    assert [(e.id, e.loan) for e in entries] == [(r.id, r.loan) for r in rows[:2]]


def _write_json_without_ids(data_dir: Path, rows: list[PortfolioLoanRow]) -> None:
    (data_dir / "fallback").mkdir(parents=True, exist_ok=True)
    records = [{k: v for k, v in to_record(r).items() if k != "id"} for r in rows]
    (data_dir / "fallback" / JSON_NAME).write_text(json.dumps(records), encoding="utf-8")


def test_file_without_ids_gets_stable_unique_ids(real):
    data_dir, data = real
    _write_json_without_ids(data_dir, [_row(1), _row(1), _row(2, zone="huanchaco")])
    first, _ = load_portfolio_entries(None, data_dir, data)
    again, _ = load_portfolio_entries(None, data_dir, data)
    ids = [e.id for e in first]
    assert len(ids) == 3
    assert len(set(ids)) == 3  # dos créditos idénticos no comparten id
    assert [e.id for e in again] == ids  # el mismo archivo da los mismos ids
    assert all(uuid.UUID(i) for i in ids)


def test_in_memory_portfolios_have_stable_unique_ids(real):
    data_dir, data = real
    for d, cat in ((data_dir, data), (NO_DATA_DIR, load_data(NO_DATA_DIR))):
        first, _ = load_portfolio_entries(None, d, cat)
        again, _ = load_portfolio_entries(None, d, cat)
        ids = [e.id for e in first]
        assert len(set(ids)) == len(ids) > 0
        assert [e.id for e in again] == ids
        assert [e.loan for e in first] == load_portfolio(None, d, cat)[0]
