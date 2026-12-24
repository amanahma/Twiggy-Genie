import re
from sqlalchemy.orm import sessionmaker


def _token(client, diet="nonveg"):
    response = client.post("/api/eval/token", json={"diet": diet, "city": "Bengaluru"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _placed_order(client, headers):
    assert client.post(
        "/api/cart/items", headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "mode": "add"},
    ).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    placed = client.post(
        "/api/orders", headers=headers,
        json={"confirmation_id": preview.json()["confirmation_id"]},
    )
    assert placed.status_code == 200
    return placed.json()


def test_order_event_stream_is_private_and_emits_status_changes(client, db_session, monkeypatch):
    import app.routers.orders as routes
    import app.services.orders as services

    test_sessions = sessionmaker(bind=db_session.get_bind(), autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(routes, "SessionLocal", test_sessions)
    monkeypatch.setattr("app.routers.orders.asyncio.sleep", _no_wait)
    owner = _token(client)
    order = _placed_order(client, owner)
    statuses = iter(["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"])
    current_status = ["PLACED"]

    def next_status(*args, **kwargs):
        current_status[0] = next(statuses)
        return current_status[0]

    def same_status(*args, **kwargs):
        return current_status[0]

    monkeypatch.setattr(routes, "compute_status", next_status)
    monkeypatch.setattr(services, "compute_status", same_status)
    stranger = _token(client)
    path = f"/api/orders/{order['id']}/events"
    assert client.get(path, headers=stranger).status_code == 404
    response = client.get(path, headers=owner)
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    statuses_seen = re.findall(r'"status":"([A-Z_]+)"', response.text)
    assert statuses_seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def test_order_event_stream_replays_stages_skipped_by_fast_clock(client, db_session, monkeypatch):
    import app.routers.orders as routes

    test_sessions = sessionmaker(bind=db_session.get_bind(), autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(routes, "SessionLocal", test_sessions)
    monkeypatch.setattr(routes, "compute_status", lambda *_args, **_kwargs: "DELIVERED")
    monkeypatch.setattr("app.routers.orders.asyncio.sleep", _no_wait)
    owner = _token(client)
    order = _placed_order(client, owner)

    response = client.get(f"/api/orders/{order['id']}/events", headers=owner)
    assert response.status_code == 200
    statuses_seen = re.findall(r'"status":"([A-Z_]+)"', response.text)
    assert statuses_seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


async def _no_wait(_seconds):
    return None
