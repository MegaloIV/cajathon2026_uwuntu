"""Esquema del perfil: mes de la evaluación del ingreso."""

import pytest
from pydantic import ValidationError

from app.schemas.profile import ClientProfileModel

BASE = {"typical_monthly_income": 5000, "fixed_expenses": 2000}


def test_evaluation_month_is_optional_and_defaults_to_none():
    profile = ClientProfileModel.model_validate(BASE)
    assert profile.evaluation_month is None
    assert profile.to_domain().evaluation_month is None


def test_evaluation_month_reaches_the_domain():
    profile = ClientProfileModel.model_validate({**BASE, "evaluation_month": 11})
    assert profile.to_domain().evaluation_month == 11


@pytest.mark.parametrize("month", [0, 13, -1, "noviembre", 1.5])
def test_rejects_invalid_evaluation_month(month):
    with pytest.raises(ValidationError):
        ClientProfileModel.model_validate({**BASE, "evaluation_month": month})


def test_rejects_evaluation_month_without_income():
    with pytest.raises(ValidationError, match="mes sin ingreso"):
        ClientProfileModel.model_validate(
            {**BASE, "no_income_months": [3, 4], "evaluation_month": 4}
        )


def test_accepts_evaluation_month_outside_no_income_months():
    profile = ClientProfileModel.model_validate(
        {**BASE, "no_income_months": [3, 4], "evaluation_month": 5}
    )
    assert profile.evaluation_month == 5
