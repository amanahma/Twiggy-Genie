def eval_token(client, diet="veg", allergens=None):
    response = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": "Bengaluru", "budget": 500})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_cart_safety_and_quantity(client):
    headers = eval_token(client)
    closed = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0301", "quantity": 1, "mode": "add"})
    assert closed.status_code == 409

    bad = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 21, "mode": "add"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "bad_quantity"

    add = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1, "mode": "add"})
    assert add.status_code in {200, 422}
