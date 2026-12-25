from collections import defaultdict, deque

from app.config import Settings, settings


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


def test_eval_token_rate_limit_is_configurable_and_uses_rolling_minute(client, monkeypatch):
    import app.routers.eval as eval_routes

    now = [100.0]
    monkeypatch.setattr(settings, "eval_token_rate_limit", 2)
    monkeypatch.setattr(eval_routes, "_calls", defaultdict(deque))
    monkeypatch.setattr(eval_routes, "monotonic", lambda: now[0])

    payload = {"diet": "veg", "city": "Bengaluru"}
    assert client.post("/api/eval/token", json=payload).status_code == 200
    assert client.post("/api/eval/token", json=payload).status_code == 200
    assert client.post("/api/eval/token", json=payload).status_code == 429

    now[0] += 60.1
    assert client.post("/api/eval/token", json=payload).status_code == 200


def test_eval_token_rate_limit_defaults_to_300_and_reads_environment(monkeypatch):
    monkeypatch.setenv("EVAL_TOKEN_RATE_LIMIT", "17")

    assert Settings(_env_file=None).eval_token_rate_limit == 17
    monkeypatch.delenv("EVAL_TOKEN_RATE_LIMIT")
    assert Settings(_env_file=None).eval_token_rate_limit == 300
