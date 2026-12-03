"""Conexión a un Postgres desechable para probar el SQL de app/db (ver --db-url)."""

from collections.abc import Iterator

import psycopg
import pytest


@pytest.fixture
def db_url(request: pytest.FixtureRequest) -> str:
    url = request.config.getoption("--db-url")
    if not url:
        pytest.skip("sin --db-url: tests contra Postgres desactivados")
    if "supabase" in url:
        pytest.fail("--db-url apunta a Supabase: los tests vacían tablas, usar un Postgres local")
    return url


@pytest.fixture
def conn(db_url) -> Iterator[psycopg.Connection]:
    with psycopg.connect(db_url, autocommit=True) as c:
        c.execute("truncate public.enfen_status restart identity cascade")
        yield c
