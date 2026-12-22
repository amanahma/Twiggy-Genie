import time

from app.config import settings


def token(client, diet="veg", allergens=None, budget=500):
    result = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": "Bengaluru", "budget": budget})
    assert result.status_code == 200
    return {"Authorization": f"Bearer {result.json()['token']}"}


def test_preview_place_and_reuse(client):
    headers = token(client)
    add = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1, "mode": "add"})
    assert add.status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]
    place = client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation_id})
    assert place.status_code == 200
    order_id = place.json()["id"]
    track = client.get(f"/api/orders/{order_id}", headers=headers)
    assert track.status_code == 200
    reuse = client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation_id})
    assert reuse.status_code == 409
    assert reuse.json()["error"]["code"] == "confirmation_used"


def test_cart_changed_invalidates_confirmation(client):
    headers = token(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2, "mode": "set"}).status_code == 200
    place = client.post("/api/orders", headers=headers, json={"confirmation_id": preview.json()["confirmation_id"]})
    assert place.status_code == 409
    assert place.json()["error"]["code"] in {"confirmation_invalidated", "cart_changed"}


def test_confirmation_expires_after_ttl(client, monkeypatch):
    monkeypatch.setattr(settings, "confirmation_ttl_seconds", 1)
    headers = token(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    time.sleep(1.1)
    place = client.post("/api/orders", headers=headers, json={"confirmation_id": preview.json()["confirmation_id"]})
    assert place.status_code == 409
    assert place.json()["error"]["code"] == "confirmation_expired"


def test_profile_change_rechecks_rules_before_place(client):
    headers = token(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    changed = client.put("/api/me/profile", headers=headers, json={"diet": "jain"})
    assert changed.status_code == 200
    place = client.post("/api/orders", headers=headers, json={"confirmation_id": preview.json()["confirmation_id"]})
    assert place.status_code == 422
    assert place.json()["error"]["code"] in {"blocked_diet", "blocked_allergen"}
    assert client.get("/api/orders", headers=headers).json() == []
