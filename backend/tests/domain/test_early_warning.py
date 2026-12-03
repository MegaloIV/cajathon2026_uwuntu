"""La alerta orienta productos y plazos según el riesgo calendario."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.early_warning import early_warning
from app.domain.engine import generate_schedules


def test_june_warns_five_months_before_november(ctx, parameters, shoemaker_request):
    # La fixture compartida inicia el riesgo en diciembre; este caso exige noviembre.
    risk = ctx.zone_monthly_risk[shoemaker_request.zone].copy()
    risk[10] = parameters.zone_alert_threshold
    ctx = replace(ctx, zone_monthly_risk={**ctx.zone_monthly_risk, shoemaker_request.zone: risk})
    req = replace(shoemaker_request, start_month=date(2027, 6, 1))
    warning = early_warning(req, ctx, parameters)
    assert warning is not None
    assert warning.max_recommended_term == 5
    assert warning.risk_months[0] == "2027-11"
    assert "noviembre" in warning.recommendation
    assert "capital de trabajo" in warning.recommendation
    assert "préstamo pequeño" in warning.recommendation
    assert "crédito normal después" in warning.recommendation
    assert not any(word in warning.recommendation.lower() for word in ("rechazar", "negar"))


def test_shared_fixture_june_risk_starts_in_december(ctx, parameters, shoemaker_request):
    warning = early_warning(
        replace(shoemaker_request, start_month=date(2027, 6, 1)), ctx, parameters
    )
    assert warning is not None
    assert warning.max_recommended_term == 6


def test_low_risk_has_no_warning(ctx, parameters, shoemaker_request):
    assert (
        early_warning(replace(shoemaker_request, zone="trujillo_cercado"), ctx, parameters) is None
    )


def test_january_rains_already_started(ctx, parameters, shoemaker_request):
    warning = early_warning(shoemaker_request, ctx, parameters)
    assert warning is not None
    assert warning.max_recommended_term == 4
    assert "ya empezó" in warning.recommendation
    result = generate_schedules(shoemaker_request, "inactive", ctx, parameters)
    assert result.early_warning == warning


@pytest.mark.parametrize(("multiple", "level"), [(1, "low"), (1.5, "medium"), (2, "high")])
def test_warning_levels_and_risk_throughout_term(
    ctx, parameters, shoemaker_request, multiple, level
):
    risk = np.full(12, multiple * parameters.zone_alert_threshold)
    ctx = replace(ctx, zone_monthly_risk={shoemaker_request.zone: risk})
    warning = early_warning(shoemaker_request, ctx, parameters)
    assert warning is not None
    assert warning.level == level
    assert warning.max_recommended_term == 12
