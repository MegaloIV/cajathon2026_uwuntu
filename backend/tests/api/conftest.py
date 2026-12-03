"""Cliente de pruebas de la API (con el lifespan, que carga el contexto)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

NO_DATA_DIR = Path(__file__).parent / "sin_datos"  # no existe a propósito


def offline_settings() -> Settings:
    """Settings sin Supabase ni .env: los tests nunca tocan la base real.

    `data_dir` apunta a una carpeta sin datos: los tests de la API usan siempre el
    catálogo de demostración, aunque se hayan corrido los ETL en esta máquina. Sin
    sesión (`auth_required=False`): la autenticación se prueba en `test_auth.py`.
    """
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        database_url=None,
        offline_mode=True,
        data_dir=NO_DATA_DIR,
        auth_required=False,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(offline_settings())) as c:
        yield c


@pytest.fixture
def valid_payload() -> dict[str, object]:
    return {
        "business_type": "footwear",
        "zone": "el_porvenir",
        "amount": 15000,
        "term_months": 12,
        "annual_rate": 0.35,
        "start_month": "2027-01",
        "profile": {
            "strong_months": [1, 2, 3, 12],
            "weak_months": [6, 8, 9],
            "no_income_months": [],
            "typical_monthly_income": 6000,
            "fixed_expenses": 2500,
            "other_household_income": 0,
        },
    }
