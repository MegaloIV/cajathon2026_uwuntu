"""La lluvia de la temporada se muestra como señal informativa y no cambia el motor."""

from copy import deepcopy

import pytest

from app.agent.cycle import today_in_lima
from app.datasets.zone_rainfall_current import RainConfirmation, current_season

OTHER_ZONE = "florencia_de_mora"  # otra zona del catálogo de demostración


def _signal(zone: str, confirmed: bool, cumulative: float | None = 2.4) -> RainConfirmation:
    return RainConfirmation(
        zone=zone,
        season=current_season(today_in_lima()),
        last_month="2027-03",
        season_ratio_to_date=1.9,
        cumulative_ratio=cumulative,
        threshold=2.0,
        confirmed=confirmed,
        confirmed_month="2027-02" if confirmed else None,
        product="preliminary",
        arid_coast=True,
    )


def _without_rain(data: dict) -> dict:
    """La respuesta sin lo que agrega la señal, para comparar los números del motor."""
    data = deepcopy(data)
    data.pop("compute_time_ms")
    data.pop("evaluation_id")
    data["notices"] = [n for n in data["notices"] if "lluvia" not in n]
    for schedule in data["schedules"]:
        if schedule["plan_b"] is not None:
            schedule["plan_b"].pop("rain_confirmation")
    return data


def _post(client, payload):
    response = client.post("/api/v1/schedules", json=payload)
    assert response.status_code == 200
    return response.json()


def test_plan_b_without_rain_data_has_no_confirmation(client, valid_payload):
    plan_b = _post(client, valid_payload)["schedules"][2]["plan_b"]
    assert plan_b is not None
    assert plan_b["rain_confirmation"] is None


def test_confirmed_zone_shows_the_signal_and_a_notice(client, valid_payload):
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", True)}
    data = _post(client, valid_payload)
    rain = data["schedules"][2]["plan_b"]["rain_confirmation"]
    assert rain["confirmed"] is True
    assert rain["cumulative_ratio"] == 2.4
    assert rain["threshold"] == 2.0
    assert rain["product"] == "preliminary"
    assert rain["confirmed_month"] == "2027-02"
    assert any("Impacto confirmado por lluvia" in n for n in data["notices"])
    assert any("solo si el cliente lo acepta" in n for n in data["notices"])


def test_unconfirmed_zone_shows_the_signal_without_a_notice(client, valid_payload):
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", False, None)}
    data = _post(client, valid_payload)
    rain = data["schedules"][2]["plan_b"]["rain_confirmation"]
    assert rain["confirmed"] is False
    assert rain["cumulative_ratio"] is None
    assert not any("Impacto confirmado" in n for n in data["notices"])


def test_signal_of_another_zone_or_season_is_not_shown(client, valid_payload):
    old = _signal("el_porvenir", True)
    stale = RainConfirmation(**{**old.__dict__, "season": "1999-2000"})
    client.app.state.rain_confirmations = {"el_porvenir": stale, "trujillo": _signal("t", True)}
    data = _post(client, valid_payload)
    assert data["schedules"][2]["plan_b"]["rain_confirmation"] is None
    assert not any("Impacto confirmado" in n for n in data["notices"])


@pytest.mark.parametrize("confirmed", [True, False])
def test_engine_numbers_do_not_change_with_the_signal(client, valid_payload, confirmed):
    base = _post(client, valid_payload)
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", confirmed)}
    with_rain = _post(client, valid_payload)
    assert _without_rain(with_rain) == _without_rain(base)


def test_planning_lists_the_signal_by_zone(client):
    base = client.get("/api/v1/planning/zones", params={"start": "2027-01", "months": 3}).json()
    assert base["rain_confirmations"] == {}
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", True)}
    data = client.get("/api/v1/planning/zones", params={"start": "2027-01", "months": 3}).json()
    assert data["rows"] == base["rows"]  # el riesgo y las metas no cambian
    assert list(data["rain_confirmations"]) == ["el_porvenir"]
    assert data["rain_confirmations"]["el_porvenir"]["confirmed"] is True
    only_other = client.get(
        "/api/v1/planning/zones", params={"start": "2027-01", "zone": OTHER_ZONE}
    ).json()
    assert only_other["rain_confirmations"] == {}


def test_committee_report_mentions_the_rain_without_changing_the_numbers(client, valid_payload):
    body = {**valid_payload, "chosen_schedule": "seasonal_plan_b"}
    base = client.post("/api/v1/schedules/committee-report", json=body).json()
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", True)}
    data = client.post("/api/v1/schedules/committee-report", json=body).json()
    assert "impacto confirmado por lluvia" in data["text"]
    assert "lluvia de la temporada" not in base["text"].lower()
    assert data["capacity"] == base["capacity"]
    assert data["cycle"] == base["cycle"]


def test_explanation_accepts_the_plan_b_with_the_signal(client, valid_payload):
    client.app.state.rain_confirmations = {"el_porvenir": _signal("el_porvenir", True)}
    schedule = _post(client, valid_payload)["schedules"][2]
    body = {
        "business_type": valid_payload["business_type"],
        "zone": valid_payload["zone"],
        "schedule": schedule,
    }
    assert client.post("/api/v1/schedules/explanation", json=body).status_code == 200
