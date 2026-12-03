"""Los casos de la demo (`data/demo/cases.json`) siguen mostrando lo que deben.

Corren con los datos reales que serviría el VPS: `data/processed/` si existe y, si no
(como en CI), la copia versionada de `data/fallback/`. Si un cambio en los datos o en el
motor rompe un caso, este test lo dice antes del ensayo.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.datasets.demo import DEMO_NOTICE
from app.main import create_app
from tests.api.conftest import offline_settings

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MIN_PLAN_B_GAIN = 0.01  # P(atraso) en strong_nino: estacional − plan B
CASES: list[dict[str, Any]] = json.loads((DATA_DIR / "demo" / "cases.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = offline_settings().model_copy(update={"data_dir": DATA_DIR})
    with TestClient(create_app(settings)) as c:
        yield c


def _evaluate(client: TestClient, case: dict[str, Any], enfen_status: str) -> dict[str, Any]:
    put = client.put("/api/v1/enfen/status", json={"status": enfen_status})
    assert put.status_code == 200
    response = client.post("/api/v1/schedules", json=case["request"])
    assert response.status_code == 200, response.text
    return response.json()


def test_cases_have_unique_ids_and_cover_the_required_stories():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    assert len({c["request"]["business_type"] for c in CASES}) >= 4  # giros distintos
    assert len({c["request"]["zone"] for c in CASES}) >= 4  # zonas distintas
    assert any(c["expect"]["grace_period"] for c in CASES)  # uno agrícola con gracia
    assert any(c["expect"]["early_warning"] == "high" for c in CASES)  # zona de alto riesgo
    assert any(c["expect"]["early_warning"] is None for c in CASES)  # y uno de contraste


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_demo_case_shows_what_it_should(client, case):
    result = _evaluate(client, case, case["enfen_status"])
    assert DEMO_NOTICE not in result["notices"], "la demo tiene que correr con datos reales"
    schedules = {s["kind"]: s for s in result["schedules"]}
    fixed, seasonal, plan_b = (
        schedules["fixed"],
        schedules["seasonal"],
        schedules["seasonal_plan_b"],
    )
    expect = case["expect"]

    # Lo que se cuenta en todos los casos: el estacional atrasa menos y la Caja no pierde.
    assert seasonal["p_late_weighted"] < fixed["p_late_weighted"]
    assert seasonal["lender_pv"] >= fixed["lender_pv"] - 0.01

    grace = seasonal["grace_period"]
    assert (grace["kind"] if grace else None) == expect["grace_period"]
    warning = result["early_warning"]
    assert (warning["level"] if warning else None) == expect["early_warning"]
    if expect["plan_b_offered"] is not None:
        assert (plan_b["plan_b"] is not None) == expect["plan_b_offered"]
    if expect["plan_b_offered"]:
        # Con margen: si el plan B gana por centésimas, el caso es frágil para la demo.
        gain = seasonal["p_late"]["strong_nino"] - plan_b["p_late"]["strong_nino"]
        assert gain >= MIN_PLAN_B_GAIN, f"el plan B solo baja el atraso en {gain:.3f}"
    if expect["max_p_late_seasonal"] is not None:
        assert seasonal["p_late_weighted"] <= expect["max_p_late_seasonal"]


def test_changing_enfen_status_changes_the_probabilities(client):
    case = next(c for c in CASES if c["id"] == "panaderia_el_porvenir")
    calm = _evaluate(client, case, "inactive")["scenarios"]
    alert = _evaluate(client, case, "alert")["scenarios"]
    assert alert["normal"] < calm["normal"]
    assert alert["extreme_nino"] > calm["extreme_nino"]
