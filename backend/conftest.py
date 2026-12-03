"""Opciones de pytest para todo el backend."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--db-url",
        default=None,
        help="Postgres desechable con las migraciones de supabase/ aplicadas (tests/db). "
        "Nunca la base de Supabase: los tests vacían tablas.",
    )
