"""Historias de la demo y regresión numérica con la fixture sintética compartida."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.contract import SCENARIOS, ClientProfile, LoanRequest
from app.domain.engine import generate_schedules
from app.domain.metrics import balances, monthly_rate


@pytest.fixture(params=["shoemaker", "avocado", "retail", "tourism"])
def demo_case(request, shoemaker_request, ctx, parameters):
    cases = {
        "shoemaker": shoemaker_request,
        "avocado": LoanRequest(
            "agriculture",
            "la_esperanza",
            10_000,
            12,
            0.30,
            date(2027, 1, 1),
            ClientProfile([4, 5], [], [8, 9, 10], 5_000, 1_500, 2_000),
        ),
        "retail": LoanRequest(
            "seasonal_retail",
            "trujillo_cercado",
            12_000,
            12,
            0.35,
            date(2027, 1, 1),
            ClientProfile([7, 12], [2, 6], [], 6_500, 3_000),
        ),
        "tourism": LoanRequest(
            "beach_tourism",
            "florencia_de_mora",
            8_000,
            12,
            0.35,
            date(2026, 7, 1),
            ClientProfile([1, 2, 12], [6, 9], [], 5_500, 2_500),
        ),
    }
    req = cases[request.param]
    return request.param, req, generate_schedules(req, "alert", ctx, parameters)


def test_demo_story(demo_case):
    name, req, result = demo_case
    fixed, seasonal, reserve = result.schedules
    if name == "shoemaker":
        assert reserve.plan_b is not None
        assert reserve.p_late["strong_nino"] < seasonal.p_late["strong_nino"]
        assert seasonal.p_late["normal"] < fixed.p_late["normal"]
        assert result.early_warning is not None
        assert seasonal.recovery_time_months < fixed.recovery_time_months
    elif name == "avocado":
        assert seasonal.grace_period is not None
        assert seasonal.grace_period.kind == "partial"
        assert seasonal.grace_period.months == ["2027-08", "2027-09", "2027-10"]
        assert [
            month for month, _, io in seasonal.installments if io
        ] == seasonal.grace_period.months
        amounts = np.array([value for _, value, _ in seasonal.installments])
        interest = balances(req.amount, req.annual_rate, amounts) * monthly_rate(req.annual_rate)
        np.testing.assert_allclose(amounts[7:10], interest[7:10], atol=0.02)
        assert seasonal.p_late["normal"] < 0.1
        assert fixed.p_late["normal"] == 1.0
    elif name == "retail":
        assert reserve.plan_b is None
        assert result.early_warning is None
        assert seasonal.p_late["normal"] < fixed.p_late["normal"]
    else:
        assert reserve.plan_b is None
        assert reserve == replace(seasonal, kind="seasonal_plan_b")
        assert (
            "El plan B no se ofrece: en esta zona no reduce el riesgo de atraso "
            "frente al cronograma estacional."
        ) in result.notices
        warning = result.early_warning
        assert warning is not None
        assert warning.max_recommended_term == 6 < req.term_months
        assert warning.risk_months[0] == "2027-01"
        assert "enero" in warning.recommendation


# Los números son de la fixture sintética y se actualizan cuando lleguen los datos reales.
# Cada fila de probabilidades sigue SCENARIOS; las filas son fijo, estacional y plan B.
EXPECTED = {
    "shoemaker": (
        [3180, 3389, 1465, 1445, 1688, 479, 945, 484, 486, 873, 1009, 1465],
        [[0.83, 0.85, 0.89, 0.95], [0.47, 0.68, 0.87, 0.96], [0.47, 0.66, 0.78, 0.91]],
        [15000, 15000, 15000],
        [6, 3, 3],
    ),
    "avocado": (
        [958, 958, 2796, 958, 1559, 958, 958, 41, 41, 41, 958, 958],
        [[1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]],
        [10000, 10000, 10000],
        [6, 4, 4],
    ),
    "retail": (
        [1371, 602, 947, 1258, 1141, 557, 1172, 1570, 1403, 942, 2101, 1172],
        [[0.58, 0.60, 0.62, 0.65], [0.49, 0.51, 0.53, 0.55], [0.49, 0.51, 0.53, 0.55]],
        [12000, 12000, 12000],
        [6, 7, 7],
    ),
    "tourism": (
        [1590, 673, 240, 579, 727, 1535, 781, 781, 781, 722, 582, 238],
        [[0.79, 0.81, 0.85, 0.91], [0.56, 0.61, 0.68, 0.80], [0.56, 0.61, 0.68, 0.80]],
        [8000, 8000, 8000],
        [6, 6, 6],
    ),
}


def test_demo_numeric_regression(demo_case):
    name, _, result = demo_case
    installments, late, pv, recovery = EXPECTED[name]
    assert [round(c) for _, c, _ in result.schedules[1].installments] == installments
    assert [[round(s.p_late[sc], 2) for sc in SCENARIOS] for s in result.schedules] == late
    assert [round(s.lender_pv) for s in result.schedules] == pv
    assert [s.recovery_time_months for s in result.schedules] == recovery
