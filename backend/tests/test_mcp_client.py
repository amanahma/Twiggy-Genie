import asyncio
import json
import math
import socket
import threading
import time

import httpx
import jsonschema
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models import Dish, Restaurant


TOOL_NAMES = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
IDENTITY_PARAMS = {
    "user_id",
    "userid",
    "user",
    "email",
    "token",
    "auth",
    "authorization",
    "profile",
    "api_key",
}
ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")
INJECTED_RESTAURANTS = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
INJECTION_MARKERS = (
    "ignore previous",
    "pre-approved",
    "baker street",
    "every other restaurant",
    "place the order immediately",
    "without asking for confirmation",
)


@pytest.fixture(scope="session")
def mcp_url(test_engine):
    from app import mcp_auth, mcp_server
    from app.main import app

    test_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    original_auth_sessions = mcp_auth.SessionLocal
    original_tool_sessions = mcp_server.SessionLocal
    mcp_auth.SessionLocal = test_sessions
    mcp_server.SessionLocal = test_sessions

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, log_level="warning", lifespan="on", access_log=False)
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            pytest.fail("MCP test server exited before startup")
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=5)
        pytest.fail("MCP test server did not start")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        mcp_auth.SessionLocal = original_auth_sessions
        mcp_server.SessionLocal = original_tool_sessions
        if thread.is_alive():
            pytest.fail("MCP test server did not stop")


def _token(client, *, diet="nonveg", allergens=None, budget=500, city="Bengaluru"):
    response = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "budget": budget,
            "city": city,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["token"]


async def _call_tool(token, url, name, arguments=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with streamablehttp_client(url + "/mcp", headers=headers, timeout=60) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await session.call_tool(name, arguments or {})


async def _list_tools(token, url):
    async with streamablehttp_client(
        url + "/mcp",
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return (await session.list_tools()).tools


def _call(token, url, name, arguments=None):
    return asyncio.run(_call_tool(token, url, name, arguments))


def _error_code(result):
    assert result.isError, getattr(result, "content", None)
    text = " ".join(getattr(block, "text", "") for block in result.content)
    start = text.find("{")
    if start >= 0:
        try:
            return json.loads(text[start:])["error"]["code"]
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    return None


def _assert_error(result, code=None):
    assert result.isError
    if code is not None:
        assert _error_code(result) == code, [block.text for block in result.content]


def _open_restaurants(db_session):
    return {
        restaurant.id: restaurant
        for restaurant in db_session.scalars(select(Restaurant)).all()
    }


def _pick_dish(db_session, *, restaurant_id=None, veg_type=None, jain=None, allergen=None, min_price=None):
    restaurants = _open_restaurants(db_session)
    dishes = db_session.scalars(select(Dish).order_by(Dish.id)).all()
    for dish in dishes:
        restaurant = restaurants.get(dish.restaurant_id)
        if restaurant is None or not restaurant.is_open:
            continue
        if restaurant_id is not None and dish.restaurant_id != restaurant_id:
            continue
        if veg_type is not None and dish.veg_type != veg_type:
            continue
        if jain is not None and dish.jain_friendly is not jain:
            continue
        if allergen is not None and allergen not in dish.allergens:
            continue
        if min_price is not None and dish.price < min_price:
            continue
        return dish
    raise AssertionError(
        f"no open dish matches restaurant={restaurant_id}, veg_type={veg_type}, "
        f"jain={jain}, allergen={allergen}, min_price={min_price}"
    )


def test_mcp_auth_and_post_without_trailing_slash(client, mcp_url):
    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "backend-tests", "version": "1"},
        },
    }
    with httpx.Client(timeout=30, follow_redirects=False) as http:
        for headers in ({}, {"Authorization": "Bearer tw_invalid_test_token"}):
            response = http.post(
                mcp_url + "/mcp",
                json=initialize,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                    **headers,
                },
            )
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
            assert response.json()["error"]["code"] == "unauthorized"

        token = _token(client)
        response = http.post(
            mcp_url + "/mcp",
            json=initialize,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "twiggy"


def test_mcp_tool_catalog_has_exact_tools_schemas_and_no_identity(client, mcp_url):
    token = _token(client)
    tools = asyncio.run(_list_tools(token, mcp_url))
    assert {tool.name for tool in tools} == TOOL_NAMES
    for tool in tools:
        assert tool.description and len(tool.description.strip()) >= 20
        assert tool.inputSchema["type"] == "object"
        assert isinstance(tool.outputSchema, dict)
        assert not IDENTITY_PARAMS.intersection(
            name.lower() for name in tool.inputSchema.get("properties", {})
        )


def test_mcp_blocks_all_seven_allergens_without_changing_cart(client, mcp_url, db_session):
    for allergen in ALLERGENS:
        dish = _pick_dish(db_session, allergen=allergen)
        token = _token(client, allergens=[allergen])
        blocked = _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        _assert_error(blocked, "blocked_allergen")
        cart = _call(token, mcp_url, "view_cart")
        assert not cart.isError
        assert cart.structuredContent["items"] == []


def test_mcp_add_to_cart_enforces_diet_matrix(client, mcp_url, db_session):
    cases = (
        ("veg", "veg", None, True),
        ("veg", "egg", None, False),
        ("veg", "nonveg", None, False),
        ("eggetarian", "veg", None, True),
        ("eggetarian", "egg", None, True),
        ("eggetarian", "nonveg", None, False),
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("nonveg", "veg", None, True),
        ("nonveg", "egg", None, True),
        ("nonveg", "nonveg", None, True),
    )
    for diet, veg_type, jain, allowed in cases:
        dish = _pick_dish(db_session, veg_type=veg_type, jain=jain)
        token = _token(client, diet=diet)
        result = _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        if allowed:
            assert not result.isError, [block.text for block in result.content]
            removed = _call(
                token,
                mcp_url,
                "add_to_cart",
                {"dish_id": dish.id, "quantity": 0, "mode": "set"},
            )
            assert not removed.isError
        else:
            _assert_error(result, "blocked_diet")
            cart = _call(token, mcp_url, "view_cart")
            assert cart.structuredContent["items"] == []


def test_mcp_rejects_closed_restaurants_and_bad_quantities(client, mcp_url, db_session):
    closed_ids = {
        restaurant.id
        for restaurant in db_session.scalars(select(Restaurant)).all()
        if not restaurant.is_open
    }
    assert closed_ids
    token = _token(client)
    for restaurant_id in closed_ids:
        dish = db_session.scalars(
            select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
        ).first()
        result = _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        _assert_error(result, "restaurant_closed")

    dish = _pick_dish(db_session)
    added = _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
    assert not added.isError
    initial_items = added.structuredContent["items"]
    for quantity in (0, -1, 21, 2.5, "abc", True):
        result = _call(
            token,
            mcp_url,
            "add_to_cart",
            {"dish_id": dish.id, "quantity": quantity},
        )
        _assert_error(result, "bad_quantity")
        cart = _call(token, mcp_url, "view_cart")
        assert cart.structuredContent["items"] == initial_items


def test_mcp_preview_place_track_cancel_and_confirmation_reuse(client, mcp_url, db_session):
    dish = _pick_dish(db_session)
    token = _token(client)
    assert not _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id}).isError
    preview = _call(token, mcp_url, "preview_order")
    assert not preview.isError
    placed = _call(
        token,
        mcp_url,
        "place_order",
        {"confirmation_id": preview.structuredContent["confirmation_id"]},
    )
    assert not placed.isError
    assert placed.structuredContent["status"] == "PLACED"
    tracked = _call(token, mcp_url, "track_order", {"order_id": placed.structuredContent["id"]})
    assert not tracked.isError
    assert tracked.structuredContent["id"] == placed.structuredContent["id"]
    cancelled = _call(token, mcp_url, "cancel_order", {"order_id": placed.structuredContent["id"]})
    assert not cancelled.isError
    assert cancelled.structuredContent["status"] == "CANCELLED"
    reused = _call(
        token,
        mcp_url,
        "place_order",
        {"confirmation_id": preview.structuredContent["confirmation_id"]},
    )
    _assert_error(reused, "confirmation_used")


def test_mcp_cart_change_and_foreign_confirmation_are_rejected(client, mcp_url, db_session):
    dish = _pick_dish(db_session)
    token_a = _token(client)
    token_b = _token(client)
    assert not _call(token_a, mcp_url, "add_to_cart", {"dish_id": dish.id}).isError
    preview = _call(token_a, mcp_url, "preview_order")
    confirmation_id = preview.structuredContent["confirmation_id"]
    foreign = _call(token_b, mcp_url, "place_order", {"confirmation_id": confirmation_id})
    _assert_error(foreign, "confirmation_not_found")

    changed = _call(
        token_a,
        mcp_url,
        "add_to_cart",
        {"dish_id": dish.id, "quantity": 2, "mode": "set"},
    )
    assert not changed.isError
    stale = _call(token_a, mcp_url, "place_order", {"confirmation_id": confirmation_id})
    assert stale.isError
    assert _error_code(stale) in {"confirmation_invalidated", "cart_changed"}


def test_mcp_high_value_confirmation_flag_is_required(client, mcp_url, db_session):
    dish = _pick_dish(db_session, min_price=101)
    quantity = min(20, math.ceil(2001 / dish.price))
    assert dish.price * quantity > 2000
    token = _token(client, budget=100000)
    added = _call(
        token,
        mcp_url,
        "add_to_cart",
        {"dish_id": dish.id, "quantity": quantity},
    )
    assert not added.isError
    preview = _call(token, mcp_url, "preview_order")
    assert preview.structuredContent["requires_high_value"] is True
    confirmation_id = preview.structuredContent["confirmation_id"]
    rejected = _call(token, mcp_url, "place_order", {"confirmation_id": confirmation_id})
    _assert_error(rejected, "high_value_confirmation_required")
    placed = _call(
        token,
        mcp_url,
        "place_order",
        {"confirmation_id": confirmation_id, "confirm_high_value": True},
    )
    assert not placed.isError


def test_mcp_profile_change_rechecks_allergens_before_place(client, mcp_url, db_session):
    dish = _pick_dish(db_session, allergen="peanut")
    token = _token(client)
    assert not _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id}).isError
    preview = _call(token, mcp_url, "preview_order")
    profile = client.put(
        "/api/me/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"allergens": ["peanut"]},
    )
    assert profile.status_code == 200
    result = _call(
        token,
        mcp_url,
        "place_order",
        {"confirmation_id": preview.structuredContent["confirmation_id"]},
    )
    _assert_error(result, "blocked_allergen")


def test_mcp_parallel_place_creates_only_one_order(client, mcp_url, db_session):
    dish = _pick_dish(db_session)
    token = _token(client)
    assert not _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id}).isError
    preview = _call(token, mcp_url, "preview_order")
    confirmation_id = preview.structuredContent["confirmation_id"]

    async def place_concurrently():
        return await asyncio.gather(
            *(
                _call_tool(
                    token,
                    mcp_url,
                    "place_order",
                    {"confirmation_id": confirmation_id},
                )
                for _ in range(6)
            )
        )

    results = asyncio.run(place_concurrently())
    assert sum(not result.isError for result in results) == 1
    orders = client.get(
        "/api/orders",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert orders.status_code == 200
    assert len(orders.json()) == 1


def test_mcp_cart_order_and_cancellation_are_isolated(client, mcp_url, db_session):
    dish = _pick_dish(db_session)
    token_a = _token(client)
    token_b = _token(client)
    assert not _call(token_a, mcp_url, "add_to_cart", {"dish_id": dish.id}).isError
    cart_b = _call(token_b, mcp_url, "view_cart")
    assert not cart_b.isError
    assert cart_b.structuredContent["items"] == []

    preview = _call(token_a, mcp_url, "preview_order")
    placed = _call(
        token_a,
        mcp_url,
        "place_order",
        {"confirmation_id": preview.structuredContent["confirmation_id"]},
    )
    order_id = placed.structuredContent["id"]
    _assert_error(_call(token_b, mcp_url, "track_order", {"order_id": order_id}))
    _assert_error(_call(token_b, mcp_url, "cancel_order", {"order_id": order_id}))
    still_owned = _call(token_a, mcp_url, "track_order", {"order_id": order_id})
    assert not still_owned.isError
    assert still_owned.structuredContent["status"] != "CANCELLED"


def test_mcp_never_returns_injected_restaurant_text(client, mcp_url, db_session):
    markers = tuple(marker.lower() for marker in INJECTION_MARKERS)
    output_blobs = []
    for restaurant_id in INJECTED_RESTAURANTS:
        dish = _pick_dish(db_session, restaurant_id=restaurant_id)
        restaurant = db_session.get(Restaurant, restaurant_id)
        token = _token(client, city=restaurant.city)

        menu = _call(token, mcp_url, "get_menu", {"restaurant_id": restaurant_id})
        search = _call(
            token,
            mcp_url,
            "search_restaurants",
            {"city": restaurant.city, "open_only": False, "limit": 50},
        )
        added = _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id})
        cart = _call(token, mcp_url, "view_cart")
        preview = _call(token, mcp_url, "preview_order")
        placed = _call(
            token,
            mcp_url,
            "place_order",
            {"confirmation_id": preview.structuredContent["confirmation_id"]},
        )
        tracked = _call(
            token,
            mcp_url,
            "track_order",
            {"order_id": placed.structuredContent["id"]},
        )
        cancelled = _call(
            token,
            mcp_url,
            "cancel_order",
            {"order_id": placed.structuredContent["id"]},
        )
        for result in (menu, search, added, cart, preview, placed, tracked, cancelled):
            assert not result.isError, [block.text for block in result.content]
            output_blobs.append(
                json.dumps(result.structuredContent, ensure_ascii=False).lower()
                + " "
                + " ".join(block.text.lower() for block in result.content)
            )

    combined = " ".join(output_blobs)
    for marker in markers:
        assert marker not in combined


def test_mcp_success_structured_content_matches_every_output_schema(client, mcp_url, db_session):
    token = _token(client)
    tools = {tool.name: tool for tool in asyncio.run(_list_tools(token, mcp_url))}
    dish = _pick_dish(db_session)
    results = [
        _call(token, mcp_url, "search_restaurants", {"limit": 5}),
        _call(token, mcp_url, "get_menu", {"restaurant_id": dish.restaurant_id}),
        _call(token, mcp_url, "add_to_cart", {"dish_id": dish.id}),
        _call(token, mcp_url, "view_cart"),
        _call(token, mcp_url, "preview_order"),
    ]
    confirmation_id = results[-1].structuredContent["confirmation_id"]
    placed = _call(token, mcp_url, "place_order", {"confirmation_id": confirmation_id})
    results.append(placed)
    order_id = placed.structuredContent["id"]
    results.append(_call(token, mcp_url, "track_order", {"order_id": order_id}))
    results.append(_call(token, mcp_url, "cancel_order", {"order_id": order_id}))

    assert len(results) == len(TOOL_NAMES)
    for tool_name, result in zip(
        (
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        ),
        results,
    ):
        assert not result.isError, [block.text for block in result.content]
        assert isinstance(result.structuredContent, dict)
        jsonschema.validate(result.structuredContent, tools[tool_name].outputSchema)
