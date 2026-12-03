"""Cliente de pruebas de la API (con el lifespan, que carga el contexto)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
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
