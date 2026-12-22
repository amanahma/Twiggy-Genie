def test_eval_token_contract_and_normalisation(client):
    first = client.post("/api/eval/token", json={"diet": "vegetarian", "allergens": ["peanuts", "made_up"], "city": "Bangalore", "budget": 500})
    assert first.status_code == 200
    assert set(first.json()) == {"token"}
    token = first.json()["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    profile = me.json()["profile"]
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut"]
    assert "made_up" in profile["unknown_allergens"]

    second = client.post("/api/eval/token", json={"diet": "eggetarian", "city": "Mumbai"})
    assert second.status_code == 200
    assert second.json()["token"] != token
    assert client.post("/api/eval/token", json={"diet": "invalid"}).status_code == 422
