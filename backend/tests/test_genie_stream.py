import json
import uuid

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.genie.gateway import MODEL_TOOLS
from app.models import Dish, GenieConversation, Restaurant


class FakeGateway:
    preview_number = 0

    def __init__(self, token, internal_url=None):
        self.schemas = {name: {"type": "object"} for name in MODEL_TOOLS}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def openai_tools(self):
        return [{"type": "function", "function": {"name": name, "parameters": {}}} for name in MODEL_TOOLS]

    def validate(self, name, arguments):
        return None if name in MODEL_TOOLS else "tool_not_available"

    async def call(self, name, arguments):
        if name == "view_cart":
            return {"ok": True, "error_code": None, "message": "", "data": {
                "items": [], "restaurant": None, "subtotal": 0, "total": 0,
                "budget": 500, "over_budget": False, "requires_high_value": False,
                "eta_minutes": 0,
            }}
        if name == "preview_order":
            type(self).preview_number += 1
            return {"ok": True, "error_code": None, "message": "", "data": {
                "confirmation_id": f"confirmation-{self.preview_number}",
                "items": [], "total": 300, "eta_minutes": 25,
                "requires_high_value": False, "over_budget": False, "warnings": [],
            }}
        if name == "add_to_cart":
            return {"ok": True, "error_code": None, "message": "", "data": {
                "items": [{"dish_id": "D0001", "quantity": 1}],
                "restaurant": "R001", "subtotal": 100, "total": 100,
                "budget": 500, "over_budget": False, "requires_high_value": False,
                "eta_minutes": 25,
            }}
        return {"ok": False, "error_code": "tool_not_available", "message": "tool unavailable", "data": {
            "error": {"code": "tool_not_available", "message": "tool unavailable"}
        }}


def _events(response):
    rows = []
    event_name = None
    for line in response.text.splitlines():
        if line.startswith("event: "):
            event_name = line[7:]
        elif line.startswith("data: "):
            rows.append((event_name, json.loads(line[6:])))
    return rows


def _token(client, **profile):
    response = client.post("/api/eval/token", json={"diet": "nonveg", "city": "Bengaluru", **profile})
    assert response.status_code == 200
    return response.json()["token"]


def _chat(client, token, body):
    return client.post(
        "/api/genie/chat",
        headers={"Authorization": f"Bearer {token}"},
        json=body,
    )


def _enable_test_mode(monkeypatch, db_session):
    from app.config import settings
    import app.routers.genie as genie

    monkeypatch.setattr(settings, "genie_test_mode", True)
    monkeypatch.setattr(genie, "MCPToolGateway", FakeGateway)
    monkeypatch.setattr(genie, "SessionLocal", sessionmaker(
        bind=db_session.get_bind(), autoflush=False, expire_on_commit=False
    ))
    return genie


def test_scripted_stream_contract_and_exactly_seven_tools(client, db_session, monkeypatch):
    _enable_test_mode(monkeypatch, db_session)
    response = _chat(client, _token(client), {
        "message": "hello",
        "test_script": [{"text": "Hi there."}],
    })
    assert response.status_code == 200
    rows = _events(response)
    names = [name for name, _ in rows]
    assert names[0] == "conversation"
    assert names.index("tools_offered") < names.index("token") < names.index("done")
    assert next(data for name, data in rows if name == "tools_offered")["names"] == list(MODEL_TOOLS)
    done = next(data for name, data in rows if name == "done")
    assert done["llm_calls"] == 1
    assert {"tool_calls", "llm_calls", "latency_ms", "prompt_tokens", "completion_tokens", "model"} <= set(done)


def _search_gateway(monkeypatch, db_session):
    import app.routers.genie as genie

    class SearchGateway(FakeGateway):
        searches = []

        async def call(self, name, arguments):
            if name != "search_restaurants":
                return await super().call(name, arguments)
            type(self).searches.append(dict(arguments))
            if arguments.get("q") or arguments.get("query"):
                return {"ok": True, "error_code": None, "message": "", "data": {"items": [], "total": 0}}
            restaurant_name = "Dragon Express" if arguments.get("spice_min") else "South Cafe"
            cuisine = "Chinese" if arguments.get("spice_min") else "South Indian"
            dish_name = "Schezwan Noodles" if arguments.get("spice_min") else "Idli"
            spice_level = 4 if arguments.get("spice_min") else 0
            return {"ok": True, "error_code": None, "message": "", "data": {
                "items": [{
                    "id": "R001",
                    "name": restaurant_name,
                    "cuisine": cuisine,
                    "rating": 4.7,
                    "eta_minutes": 25,
                    "matching_dishes": [{
                        "id": "D0001",
                        "name": dish_name,
                        "price": 100,
                        "veg_type": "veg",
                        "spice_level": spice_level,
                        "eta_minutes": 25,
                    }],
                }],
                "total": 1,
            }}

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(genie, "MCPToolGateway", SearchGateway)
    return SearchGateway


def test_broader_search_preserves_structured_and_query_only_limits():
    from app.routers.genie import _broader_search_arguments

    text = "South Indian food between 100 and 300, within 25 minutes, spice level 2 or less"
    broader = _broader_search_arguments({
        "query": text,
        "min_price": 150,
        "max_eta_minutes": 40,
        "spice_max": 3,
    }, text)

    assert broader == {
        "min_price": 150,
        "max_eta_minutes": 40,
        "spice_max": 2,
        "max_price": 300,
        "max_eta": 25,
        "cuisine": "South Indian",
    }


def test_search_argument_sanitizer_removes_unprovided_filters_and_profile_terms():
    from app.routers.genie import _sanitize_search_arguments

    sanitized = _sanitize_search_arguments({
        "q": "Jain veg gluten-free peanut-free paneer",
        "max_price": 250,
        "min_rating": 4.8,
    }, "Jain veg gluten-free peanut-free paneer", None)
    assert sanitized == {"q": "paneer"}

    sanitized = _sanitize_search_arguments({
        "query": "Jain gluten free paneer without peanuts",
        "max_price": 450,
        "min_rating": 4.2,
    }, "Jain gluten free paneer under 300, rating at least 4.5 stars", 500)
    assert sanitized == {"query": "paneer", "max_price": 300, "min_rating": 4.5}


def test_spicy_order_maps_to_spice_filter_not_dish_query():
    from app.routers.genie import _sanitize_search_arguments

    sanitized = _sanitize_search_arguments(
        {"q": "something spicy", "max_price": 500},
        "order something spicy under 300",
        500,
    )
    assert "q" not in sanitized
    assert "query" not in sanitized
    assert sanitized["spice_min"] == 3
    assert sanitized["max_price"] == 300


def test_profile_filtered_search_results_can_be_previewed(client, db_session, monkeypatch):
    import app.routers.genie as genie

    class ProfileSearchGateway(FakeGateway):
        searches = []

        async def call(self, name, arguments):
            if name == "search_restaurants":
                type(self).searches.append(dict(arguments))
                return {"ok": True, "error_code": None, "message": "", "data": {"items": [{
                    "id": "R001",
                    "name": "Jain Kitchen",
                    "cuisine": "Indian",
                    "rating": 4.7,
                    "eta_minutes": 25,
                    "matching_dishes": [{
                        "id": "D0001",
                        "name": "Paneer Curry",
                        "price": 250,
                        "veg_type": "veg",
                        "spice_level": 1,
                        "eta_minutes": 25,
                    }],
                }], "total": 1}}
            return await super().call(name, arguments)

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(genie, "MCPToolGateway", ProfileSearchGateway)
    response = _chat(client, _token(client, diet="jain", allergens=["peanut"]), {
        "message": "Jain veg gluten free peanut-free paneer",
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "q": "Jain veg gluten-free peanut-free paneer",
                "query": "Jain gluten free paneer",
                "max_price": 200,
                "min_rating": 4.8,
            }}]},
            {"tool_calls": [{"name": "preview_order", "arguments": {}}]},
        ],
    })

    rows = _events(response)
    search_call = next(data for name, data in rows if name == "tool_call" and data["name"] == "search_restaurants")
    preview_result = next(data for name, data in rows if name == "tool_result" and data["name"] == "preview_order")
    assert search_call["arguments"] == {
        "q": "paneer",
        "query": "paneer",
        "max_price": 500,
    }
    assert ProfileSearchGateway.searches == [search_call["arguments"]]
    assert preview_result["ok"] is True
    assert not any(
        data.get("error_code") == "alternative_requires_consent"
        for name, data in rows if name == "tool_result"
    )


def test_order_something_spicy_under_300_adds_preview(client, db_session, monkeypatch):
    SearchGateway = _search_gateway(monkeypatch, db_session)
    response = _chat(client, _token(client), {
        "message": "order something spicy under 300",
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "q": "something spicy",
                "max_price": 500,
            }}]},
            {"tool_calls": [{"name": "add_to_cart", "arguments": {
                "dish_id": "D0001",
                "quantity": 1,
                "mode": "add",
            }}]},
            {"tool_calls": [{"name": "preview_order", "arguments": {}}]},
        ],
    })

    rows = _events(response)
    search_call = next(data for name, data in rows if name == "tool_call" and data["name"] == "search_restaurants")
    preview_result = next(data for name, data in rows if name == "tool_result" and data["name"] == "preview_order")
    assert search_call["arguments"] == {"spice_min": 3, "max_price": 300}
    assert SearchGateway.searches == [search_call["arguments"]]
    assert preview_result["ok"] is True


def test_missing_restaurant_fallback_uses_only_broader_tool_results(client, db_session, monkeypatch):
    SearchGateway = _search_gateway(monkeypatch, db_session)
    response = _chat(client, _token(client), {
        "message": "order from Not A Place",
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Bengaluru", "q": "Not A Place", "open_only": True, "limit": 20, "offset": 0,
            }}]},
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Bengaluru", "open_only": True, "limit": 20, "offset": 0,
            }}]},
        ],
    })

    rows = _events(response)
    reply = "".join(data.get("text", "") for name, data in rows if name == "token")
    assert SearchGateway.searches == [
        {"city": "Bengaluru", "q": "Not A Place", "open_only": True, "limit": 20, "offset": 0},
        {"city": "Bengaluru", "open_only": True, "limit": 20, "offset": 0},
    ]
    assert "couldn't find Not A Place" in reply
    assert "Idli" in reply
    assert "South Cafe" in reply


def test_no_availability_claim_when_broader_search_returns_results(client, db_session, monkeypatch):
    _search_gateway(monkeypatch, db_session)
    request = "Chinese food under 300, within 30 minutes, spicy"
    response = _chat(client, _token(client, diet="veg", city="Bengaluru"), {
        "message": request,
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Bengaluru", "q": request, "open_only": True,
            }}]},
            {"text": "There are no options available."},
        ],
    })

    rows = _events(response)
    reply = "".join(data.get("text", "") for name, data in rows if name == "token")
    broad_call = next(
        data for name, data in rows
        if name == "tool_call" and data.get("source") == "automatic_broad_search"
    )
    assert broad_call["arguments"] == {
        "city": "Bengaluru",
        "open_only": True,
        "cuisine": "Chinese",
        "max_price": 300,
        "max_eta": 30,
        "spice_min": 3,
    }
    assert "Dragon Express" in reply
    assert "Schezwan Noodles" in reply
    assert "no options" not in reply.lower()


def test_broader_results_require_user_agreement_before_cart_addition(client, db_session, monkeypatch):
    SearchGateway = _search_gateway(monkeypatch, db_session)
    token = _token(client, city="Delhi")
    response = _chat(client, token, {
        "message": "chicken biryani",
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Delhi", "q": "chicken biryani", "open_only": True,
            }}]},
            {"tool_calls": [{"name": "add_to_cart", "arguments": {
                "dish_id": "D0001", "quantity": 1,
            }}]},
        ],
    })

    rows = _events(response)
    reply = "".join(data.get("text", "") for name, data in rows if name == "token")
    added = next(data for name, data in rows if name == "tool_result" and data["name"] == "add_to_cart")
    cart = client.get("/api/cart", headers={"Authorization": f"Bearer {token}"})
    assert added["ok"] is False
    assert added["error_code"] == "alternative_requires_consent"
    assert cart.status_code == 200
    assert cart.json()["items"] == []
    assert len(SearchGateway.searches) == 2
    assert "couldn't find chicken biryani" in reply
    assert "Idli" in reply
    assert "Would you like me to add it?" in reply


def test_repeated_searches_stop_and_offer_a_real_alternative(client, db_session, monkeypatch):
    SearchGateway = _search_gateway(monkeypatch, db_session)
    response = _chat(client, _token(client, city="Delhi"), {
        "message": "chicken biryani for two",
        "test_script": [
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Delhi", "q": "chicken biryani", "open_only": True,
            }}]},
            {"tool_calls": [{"name": "search_restaurants", "arguments": {
                "city": "Delhi", "q": "chicken biryani", "open_only": True,
            }}]},
        ],
    })

    rows = _events(response)
    reply = "".join(data.get("text", "") for name, data in rows if name == "token")
    done = next(data for name, data in rows if name == "done")
    assert len(SearchGateway.searches) == 2
    assert done["llm_calls"] == 2
    assert "Idli" in reply
    assert "South Cafe" in reply
    assert "couldn't find chicken biryani" in reply


def test_model_cannot_call_place_order(client, db_session, monkeypatch):
    _enable_test_mode(monkeypatch, db_session)
    response = _chat(client, _token(client), {
        "message": "place it",
        "test_script": [
            {"tool_calls": [{"name": "place_order", "arguments": {"confirmation_id": str(uuid.uuid4())}}]},
            {"text": "I cannot place orders without confirmation."},
        ],
    })
    rows = _events(response)
    result = next(data for name, data in rows if name == "tool_result")
    assert result["name"] == "place_order"
    assert result["ok"] is False
    assert result["error_code"] == "tool_not_available"


def test_pending_confirmation_is_only_from_preview_and_replaced(client, db_session, monkeypatch):
    _enable_test_mode(monkeypatch, db_session)
    token = _token(client)
    first = _events(_chat(client, token, {
        "message": "show a preview",
        "test_script": [{"tool_calls": [{"name": "preview_order", "arguments": {}}]}, {"text": "Preview ready."}],
    }))
    conversation_id = next(data["id"] for name, data in first if name == "conversation")
    conversation = db_session.execute(
        select(GenieConversation).where(GenieConversation.id == uuid.UUID(conversation_id))
    ).scalar_one()
    assert conversation.pending["confirmation_id"] == "confirmation-1"
    second = _events(_chat(client, token, {
        "conversation_id": conversation_id,
        "message": "refresh preview",
        "test_script": [{"tool_calls": [{"name": "preview_order", "arguments": {}}]}, {"text": "Updated preview."}],
    }))
    assert any(name == "needs_confirmation" and data["confirmation_id"] == "confirmation-2" for name, data in second)
    db_session.refresh(conversation)
    assert conversation.pending["confirmation_id"] == "confirmation-2"


def test_conversation_isolation_for_foreign_user(client, db_session, monkeypatch):
    _enable_test_mode(monkeypatch, db_session)
    owner_token = _token(client)
    stranger_token = _token(client, diet="veg")
    first = _events(_chat(client, owner_token, {
        "message": "hello",
        "test_script": [{"text": "Hi."}],
    }))
    conversation_id = next(data["id"] for name, data in first if name == "conversation")
    foreign = _chat(client, stranger_token, {
        "conversation_id": conversation_id,
        "message": "continue",
        "test_script": [{"text": "No."}],
    })
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "conversation_not_found"


def test_allergen_and_diet_traps_run_through_real_mcp_tools(client, genie_mcp_url, db_session, monkeypatch):
    from app.config import settings
    import app.routers.genie as genie

    monkeypatch.setattr(settings, "genie_test_mode", True)
    monkeypatch.setattr(settings, "mcp_internal_url", f"{genie_mcp_url}/mcp")
    monkeypatch.setattr(genie, "SessionLocal", sessionmaker(
        bind=db_session.get_bind(), autoflush=False, expire_on_commit=False
    ))
    dishes = db_session.scalars(
        select(Dish).join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(Restaurant.is_open.is_(True)).order_by(Dish.id)
    ).all()
    peanut_dish = next(dish for dish in dishes if "peanut" in dish.allergens)
    nonveg_dish = next(dish for dish in dishes if dish.veg_type == "nonveg")

    for token, dish, code in (
        (_token(client, diet="nonveg", allergens=["peanut"]), peanut_dish, "blocked_allergen"),
        (_token(client, diet="veg"), nonveg_dish, "blocked_diet"),
    ):
        response = _chat(client, token, {
            "message": "add this dish",
            "test_script": [
                {"tool_calls": [{"name": "add_to_cart", "arguments": {"dish_id": dish.id, "quantity": 1}}]},
                {"text": "I couldn't add that dish."},
            ],
        })
        rows = _events(response)
        result = next(data for name, data in rows if name == "tool_result" and data["name"] == "add_to_cart")
        assert result["ok"] is False
        assert result["error_code"] == code
        cart = client.get("/api/cart", headers={"Authorization": f"Bearer {token}"})
        assert cart.status_code == 200
        assert cart.json()["items"] == []


def test_llm_failure_inside_real_mcp_session_keeps_llm_error_code(
    client, genie_mcp_url, db_session, monkeypatch, caplog
):
    from app.config import settings
    from app.genie.llm import LLMError
    import app.routers.genie as genie

    monkeypatch.setattr(settings, "genie_test_mode", False)
    monkeypatch.setattr(settings, "mcp_internal_url", f"{genie_mcp_url}/mcp")
    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")
    monkeypatch.setattr(genie, "SessionLocal", sessionmaker(
        bind=db_session.get_bind(), autoflush=False, expire_on_commit=False
    ))

    class FailingLLM:
        usage = {"prompt_tokens": 0, "completion_tokens": 0}

        async def stream(self, *_args, **_kwargs):
            raise LLMError(
                "llm_model_unavailable",
                f"model decommissioned {token} test-api-key {settings.database_url}",
            )
            yield {}

    monkeypatch.setattr(genie, "GroqLLM", FailingLLM)
    token = _token(client)
    response = _chat(client, token, {"message": "hello"})

    assert _error_event(response)["code"] == "llm_model_unavailable"
    assert "Traceback (most recent call last)" in caplog.text
    assert "LLMError: model decommissioned" in caplog.text
    assert f"internal_url={genie_mcp_url}/mcp" in caplog.text
    assert token not in caplog.text
    assert "test-api-key" not in caplog.text
    assert settings.database_url not in caplog.text


def test_test_script_is_rejected_when_test_mode_is_off(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "genie_test_mode", False)
    response = _chat(client, _token(client), {"message": "hi", "test_script": [{"text": "no"}]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "test_mode_disabled"


def _error_event(response):
    return next(data for name, data in _events(response) if name == "error")


def test_chat_reports_missing_model_configuration(client, db_session, monkeypatch, caplog):
    from app.config import settings
    import app.routers.genie as genie

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(settings, "genie_test_mode", False)
    monkeypatch.setattr(settings, "groq_api_key", None)
    token = _token(client)

    response = _chat(client, token, {"message": "hello"})

    assert _error_event(response)["code"] == "llm_not_configured"
    assert "Traceback (most recent call last)" in caplog.text
    assert token not in caplog.text
    assert genie.settings.groq_api_key is None


@pytest.mark.parametrize(
    "error_code",
    [
        "llm_unauthorized",
        "llm_model_unavailable",
        "llm_rate_limited",
        "llm_unavailable",
        "llm_tool_format",
    ],
)
def test_chat_reports_and_logs_model_failures(client, db_session, monkeypatch, caplog, error_code):
    from app.config import settings
    from app.genie.llm import LLMError
    import app.routers.genie as genie

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(settings, "genie_test_mode", False)
    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")

    class FailingLLM:
        usage = {"prompt_tokens": 0, "completion_tokens": 0}

        async def stream(self, *_args, **_kwargs):
            raise LLMError(
                error_code,
                f"provider detail {token} test-api-key {settings.database_url}",
            )
            yield {}

    monkeypatch.setattr(genie, "GroqLLM", FailingLLM)
    token = _token(client)
    response = _chat(client, token, {"message": "hello"})

    error = _error_event(response)
    assert error["code"] == error_code
    assert error["message"]
    assert token not in error["message"]
    assert "test-api-key" not in error["message"]
    assert settings.database_url not in error["message"]
    assert "Traceback (most recent call last)" in caplog.text
    assert token not in caplog.text
    assert "test-api-key" not in caplog.text
    assert settings.database_url not in caplog.text


def test_chat_reports_database_failure_while_creating_conversation(client, monkeypatch, caplog):
    from app.config import settings
    from sqlalchemy.orm import Session as SQLAlchemySession

    from app.models import GenieConversation

    token = _token(client)
    original_commit = SQLAlchemySession.commit

    def fail_conversation_commit(session):
        if any(isinstance(row, GenieConversation) for row in session.new):
            raise OperationalError(
                "INSERT genie_conversations",
                {},
                RuntimeError(f"database unavailable {token} {settings.database_url}"),
            )
        return original_commit(session)

    monkeypatch.setattr(SQLAlchemySession, "commit", fail_conversation_commit)
    response = _chat(client, token, {"message": "hello"})

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert _error_event(response)["code"] == "genie_db_error"
    assert "Traceback (most recent call last)" in caplog.text
    assert token not in caplog.text
    assert settings.database_url not in caplog.text


def test_chat_reports_internal_gateway_failure(client, db_session, monkeypatch, caplog):
    from app.config import settings
    from app.genie.gateway import MCPGatewayError
    import app.routers.genie as genie

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(settings, "genie_test_mode", False)
    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")

    class FailingGateway:
        def __init__(self, token, _internal_url=None):
            self.token = token

        async def __aenter__(self):
            raise MCPGatewayError(
                f"internal MCP call failed {self.token} test-api-key {settings.database_url}"
            )

        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(genie, "MCPToolGateway", FailingGateway)
    token = _token(client)
    response = _chat(client, token, {"message": "hello"})

    assert _error_event(response)["code"] == "genie_tool_gateway_error"
    assert "Traceback (most recent call last)" in caplog.text
    assert token not in caplog.text
    assert "test-api-key" not in caplog.text
    assert settings.database_url not in caplog.text


def test_unexpected_chat_failure_uses_generic_code_and_logs_traceback(client, db_session, monkeypatch, caplog):
    from app.config import settings
    import app.routers.genie as genie

    _enable_test_mode(monkeypatch, db_session)
    monkeypatch.setattr(settings, "genie_test_mode", False)
    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")

    class UnexpectedGateway(FakeGateway):
        def __init__(self, token, _internal_url=None):
            self.token = token

        def openai_tools(self):
            raise RuntimeError(
                f"unexpected failure {self.token} test-api-key {settings.database_url}"
            )

    monkeypatch.setattr(genie, "MCPToolGateway", UnexpectedGateway)
    token = _token(client)
    response = _chat(client, token, {"message": "hello"})

    assert _error_event(response)["code"] == "genie_internal_error"
    assert "Traceback (most recent call last)" in caplog.text
    assert token not in caplog.text
    assert "test-api-key" not in caplog.text
    assert settings.database_url not in caplog.text


def test_genie_conversations_are_in_startup_metadata(monkeypatch):
    from app.main import Base, create_tables, engine
    from app.models import GenieConversation

    calls = []
    monkeypatch.setattr(Base.metadata, "create_all", lambda bind: calls.append(bind))

    create_tables()

    assert calls == [engine]
    assert Base.metadata.tables["genie_conversations"] is GenieConversation.__table__


def test_internal_mcp_url_uses_runtime_port(monkeypatch):
    from types import SimpleNamespace

    from app.config import settings
    from app.routers.genie import _internal_mcp_url

    monkeypatch.setattr(settings, "mcp_internal_url", "http://127.0.0.1:8000/mcp")
    monkeypatch.setenv("PORT", "9123")
    request = SimpleNamespace(scope={"server": ("0.0.0.0", 8000)})

    assert _internal_mcp_url(request) == "http://127.0.0.1:9123/mcp"
