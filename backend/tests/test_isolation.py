def eval_headers(client):
    response = client.post("/api/eval/token", json={})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_carts_and_orders_are_isolated(client):
    a = eval_headers(client)
    b = eval_headers(client)
    assert client.post("/api/cart/items", headers=a, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=a)
    assert preview.status_code == 200
    confirmation_id = preview.json()["confirmation_id"]
    assert client.post("/api/orders/preview", headers=b).status_code == 409
    assert client.post("/api/orders", headers=b, json={"confirmation_id": confirmation_id}).status_code == 404
