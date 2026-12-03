def test_catalogs_have_business_types_and_zones(client):
    business_types = client.get("/api/v1/catalogs/business-types").json()
    zones = client.get("/api/v1/catalogs/zones").json()
    assert {"id", "name", "sector"} <= set(business_types[0])
    assert all(z["risk_level"] in {"low", "medium", "high"} for z in zones)


def test_sample_profile_uses_business_season(client):
    response = client.post(
        "/api/v1/profile",
        json={
            "conversation": "Vendo zapatos, en verano y en Navidad me va mejor.",
            "business_type": "footwear",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["origin"] == "demo"
    assert 12 in data["profile"]["strong_months"]
    assert data["notices"]


def test_profile_rejects_too_short_conversation(client):
    assert client.post("/api/v1/profile", json={"conversation": "hola"}).status_code == 422
