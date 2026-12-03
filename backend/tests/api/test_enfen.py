import pytest


def test_initial_status_is_demo(client):
    data = client.get("/api/v1/enfen/status").json()
    assert data["status"] in {"inactive", "watch", "alert"}
    assert data["changed_in_demo"] is False


def test_put_changes_status_and_marks_demo(client):
    response = client.put(
        "/api/v1/enfen/status", json={"status": "alert", "expected_magnitude": "strong"}
    )
    assert response.status_code == 200
    data = client.get("/api/v1/enfen/status").json()
    assert data["status"] == "alert"
    assert data["expected_magnitude"] == "strong"
    assert data["changed_in_demo"] is True


def test_put_rejects_unknown_status(client):
    assert client.put("/api/v1/enfen/status", json={"status": "emergencia"}).status_code == 422


def test_scenarios_sum_to_one(client):
    probabilities = client.get("/api/v1/scenarios").json()["probabilities"]
    assert set(probabilities) == {
        "normal",
        "heavy_rains",
        "strong_nino",
        "extreme_nino",
    }
    assert sum(probabilities.values()) == pytest.approx(1.0)


def test_switching_to_alert_raises_nino_probability(client):
    client.put("/api/v1/enfen/status", json={"status": "inactive"})
    before = client.get("/api/v1/scenarios").json()["probabilities"]
    client.put("/api/v1/enfen/status", json={"status": "alert"})
    after = client.get("/api/v1/scenarios").json()["probabilities"]
    assert after["strong_nino"] > before["strong_nino"]
    assert after["normal"] < before["normal"]
