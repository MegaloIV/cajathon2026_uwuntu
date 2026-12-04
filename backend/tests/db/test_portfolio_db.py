from collections.abc import Iterator
from dataclasses import replace
from datetime import date

import psycopg
import pytest

from app.datasets.context import CatalogBusinessType, CatalogZone, LoadedData, demo_data
from app.datasets.portfolio import DB_DOWN_NOTICE, load_portfolio, load_portfolio_entries
from app.db.catalogs import BusinessTypeRow, ZoneRow, upsert_business_types, upsert_zones
from app.db.pool import Pool
from app.db.portfolio import (
    PortfolioLoanRow,
    delete_stale_portfolio,
    fetch_portfolio,
    fetch_portfolio_rows,
    upsert_portfolio,
)
from app.domain.contract import ClientProfile, LoanRequest
from scripts.load_portfolio import load

LOAN = LoanRequest(
    business_type="footwear",
    zone="el_porvenir",
    amount=12_500.0,
    term_months=12,
    annual_rate=0.35,
    start_month=date(2026, 6, 1),
    profile=ClientProfile(
        strong_months=[1, 2, 12],
        weak_months=[6, 8, 9],
        no_income_months=[],
        typical_monthly_income=6_120.0,
        fixed_expenses=2_480.0,
        other_household_income=350.0,
        other_debt_payments=150.0,
    ),
)


def _row(i: int, has_ruc: bool = False, **changes: object) -> PortfolioLoanRow:
    return PortfolioLoanRow(
        id=f"00000000-0000-0000-0000-{i:012d}", loan=replace(LOAN, **changes), has_ruc=has_ruc
    )


@pytest.fixture
def portfolio_conn(db_url) -> Iterator[psycopg.Connection]:
    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute(
            "truncate public.portfolio_loans, public.zone_business_types, public.zones, "
            "public.business_types cascade"
        )
        upsert_zones(c, [ZoneRow("el_porvenir", "El Porvenir", "Trujillo", "La Libertad")])
        upsert_business_types(
            c,
            [
                BusinessTypeRow("footwear", "Calzado", "footwear"),
                BusinessTypeRow("bakery", "Panadería", "bakery"),
            ],
        )
        yield c


def _catalog() -> LoadedData:
    """Catálogo real mínimo (no de demostración) con los ids de la base de prueba."""
    demo = demo_data()
    return replace(
        demo,
        business_types=(CatalogBusinessType("footwear", "Calzado", "footwear"),),
        zones=(CatalogZone("el_porvenir", "El Porvenir", "Trujillo", "La Libertad", 0, 0, 1, 0.5),),
        is_demo=False,
        notices=[],
    )


def test_empty_portfolio(portfolio_conn):
    assert fetch_portfolio(portfolio_conn) == []


def test_upsert_round_trips_the_loan(portfolio_conn):
    upsert_portfolio(portfolio_conn, [_row(1, has_ruc=True), _row(2)])
    assert fetch_portfolio(portfolio_conn) == [LOAN, LOAN]
    has_ruc = portfolio_conn.execute(
        "select has_ruc, is_synthetic, source from public.portfolio_loans order by id"
    ).fetchall()
    assert has_ruc == [(True, True, "synthetic_portfolio"), (False, True, "synthetic_portfolio")]


def test_upsert_updates_by_id(portfolio_conn):
    upsert_portfolio(portfolio_conn, [_row(1)])
    upsert_portfolio(portfolio_conn, [_row(1, amount=9_000.0, business_type="bakery")])
    (loan,) = fetch_portfolio(portfolio_conn)
    assert (loan.amount, loan.business_type) == (9_000.0, "bakery")


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": 0.0},
        {"term_months": 0},
        {"annual_rate": 1.5},
        {"annual_rate": -0.1},
        {"start_month": date(2026, 6, 15)},
        {"profile": replace(LOAN.profile, strong_months=[13])},
        {"profile": replace(LOAN.profile, fixed_expenses=-1.0)},
    ],
)
def test_checks_reject_invalid_loans(portfolio_conn, changes):
    with pytest.raises(psycopg.errors.CheckViolation):
        upsert_portfolio(portfolio_conn, [_row(1, **changes)])


@pytest.mark.parametrize("changes", [{"zone": "atlantida"}, {"business_type": "mining"}])
def test_unknown_zone_or_business_type_is_rejected(portfolio_conn, changes):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        upsert_portfolio(portfolio_conn, [_row(1, **changes)])


def test_table_has_no_personal_data_columns(portfolio_conn):
    columns = {
        c
        for (c,) in portfolio_conn.execute(
            "select column_name from information_schema.columns where table_name = %s",
            ("portfolio_loans",),
        ).fetchall()
    }
    assert "has_ruc" in columns
    assert not {"ruc", "dni", "name", "client_name"} & columns


def test_stale_loans_are_deleted_only_for_the_source(portfolio_conn):
    other = replace(_row(9), source="caja_trujillo", is_synthetic=False)
    upsert_portfolio(portfolio_conn, [_row(1), _row(2), other])
    assert delete_stale_portfolio(portfolio_conn, [_row(1)]) == 1
    sources = portfolio_conn.execute(
        "select id::text, source from public.portfolio_loans order by id"
    ).fetchall()
    assert sources == [(_row(1).id, "synthetic_portfolio"), (other.id, "caja_trujillo")]


def test_load_script_is_idempotent(portfolio_conn, db_url):
    rows = [_row(1), _row(2, has_ruc=True), _row(3)]
    with psycopg.connect(db_url) as conn:
        assert load(conn, rows) == 0
    with psycopg.connect(db_url) as conn:
        assert load(conn, rows) == 0
    assert len(fetch_portfolio(portfolio_conn)) == 3
    with psycopg.connect(db_url) as conn:
        assert load(conn, rows[:2]) == 1  # un crédito menos en el archivo: se borra
    assert len(fetch_portfolio(portfolio_conn)) == 2


def test_load_script_is_all_or_nothing(portfolio_conn, db_url):
    upsert_portfolio(portfolio_conn, [_row(1)])
    with psycopg.connect(db_url) as conn, pytest.raises(psycopg.errors.ForeignKeyViolation):
        load(conn, [_row(2), _row(3, zone="atlantida")])
    assert len(fetch_portfolio(portfolio_conn)) == 1


def test_load_portfolio_reads_supabase_first(portfolio_conn, db_url, tmp_path):
    upsert_portfolio(portfolio_conn, [_row(1), _row(2, business_type="bakery")])
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        loans, notices = load_portfolio(pool, tmp_path, _catalog())
    assert loans == [LOAN]  # la panadería no está en el catálogo cargado: se descarta
    assert "leídos de Supabase" in notices[0]
    assert any("Se descartaron 1 créditos" in n for n in notices)
    assert DB_DOWN_NOTICE not in notices


def test_rows_keep_the_uuid_of_each_loan(portfolio_conn):
    rows = [_row(2), _row(1, has_ruc=True, business_type="bakery")]
    upsert_portfolio(portfolio_conn, rows)
    assert fetch_portfolio_rows(portfolio_conn) == sorted(rows, key=lambda r: r.id)


def test_entries_from_supabase_keep_the_real_ids(portfolio_conn, db_url, tmp_path):
    upsert_portfolio(portfolio_conn, [_row(1), _row(2, business_type="bakery"), _row(3)])
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        entries, _ = load_portfolio_entries(pool, tmp_path, _catalog())
    assert [e.id for e in entries] == [_row(1).id, _row(3).id]  # sin la panadería


def test_empty_table_falls_back_to_memory(portfolio_conn, db_url, tmp_path):
    with Pool(db_url, min_size=1, max_size=2, kwargs={"autocommit": True}) as pool:
        loans, notices = load_portfolio(pool, tmp_path, _catalog())
    assert loans
    assert "en memoria" in notices[0]


def test_only_sessions_read_and_only_the_api_writes(portfolio_conn, db_url):
    upsert_portfolio(portfolio_conn, [_row(1)])
    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute("set role authenticated")
        assert c.execute("select count(*) from public.portfolio_loans").fetchone() == (1,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("delete from public.portfolio_loans")
        c.execute("reset role")
        c.execute("set role anon")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("select count(*) from public.portfolio_loans")
