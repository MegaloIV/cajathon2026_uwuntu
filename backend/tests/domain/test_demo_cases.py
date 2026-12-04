"""Historias de la demo y regresión numérica con la fixture sintética compartida."""

from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.domain.contract import SCENARIOS, ClientProfile, LoanRequest
from app.domain.engine import PLAN_B_NOT_OFFERED_NOTICE, generate_schedules
from app.domain.metrics import balances, monthly_rate


@pytest.fixture(params=["shoemaker", "avocado", "retail", "tourism"])
def demo_case(request, shoemaker_request, ctx, parameters):
    cases = {
        "shoemaker": replace(shoemaker_request, amount=14_500),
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
            4_000,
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
    assert not any("supera la capacidad de pago" in notice for notice in result.notices)
    if name == "shoemaker":
        # Con la caja acumulada, el plan B ya no baja la presión de pago en un Niño fuerte: no
        # se ofrece (los casos de la panadería y las confecciones sí lo traen).
        assert reserve.plan_b is None
        assert PLAN_B_NOT_OFFERED_NOTICE in result.notices
        # El fijo acumula más ahorro al cobrar menos al inicio de la campaña.
        assert seasonal.p_late["normal"] > fixed.p_late["normal"]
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
        # El ahorro de la cosecha también cubre las cuotas fijas sin cosecha.
        assert fixed.p_late["normal"] == seasonal.p_late["normal"] == 0.0
    elif name == "retail":
        assert reserve.plan_b is None
        assert result.early_warning is None
        assert seasonal.p_late["normal"] < fixed.p_late["normal"]
    else:
        assert reserve.plan_b is None
        assert reserve == replace(seasonal, kind="seasonal_plan_b")
        assert PLAN_B_NOT_OFFERED_NOTICE in result.notices
        warning = result.early_warning
        assert warning is not None
        assert warning.max_recommended_term == 6 < req.term_months
        assert warning.risk_months[0] == "2027-01"
        assert "enero" in warning.recommendation


# Los números son de la fixture sintética y se actualizan cuando lleguen los datos reales.
# Cada fila de probabilidades sigue SCENARIOS; las filas son fijo, estacional y plan B.
EXPECTED = {
    "shoemaker": (
        [2120, 2260, 2044, 1169, 1341, 635, 1254, 645, 648, 1164, 1345, 2123],
        [[0.0, 0.01, 0.17, 0.54], [0.01, 0.08, 0.38, 0.71], [0.01, 0.08, 0.38, 0.71]],
        [14500, 14500, 14500],
        [6, 5, 5],
    ),
    "avocado": (
        [958, 958, 958, 3177, 1210, 958, 958, 41, 41, 41, 958, 958],
        [[0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]],
        [10000, 10000, 10000],
        [6, 4, 4],
    ),
    "retail": (
        [941, 579, 1263, 1132, 1522, 557, 2296, 1272, 1146, 1146, 1145, 1172],
        [[0.08, 0.1, 0.12, 0.14], [0.05, 0.05, 0.06, 0.07], [0.05, 0.05, 0.06, 0.07]],
        [12000, 12000, 12000],
        [6, 7, 7],
    ),
    "tourism": (
        [391, 391, 240, 391, 391, 685, 391, 391, 391, 391, 391, 238],
        [[0.01, 0.01, 0.01, 0.01], [0.01, 0.01, 0.01, 0.01], [0.01, 0.01, 0.01, 0.01]],
        [4000, 4000, 4000],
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
