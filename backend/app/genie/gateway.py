import json
import uuid
from contextlib import AsyncExitStack
from sys import exc_info

import jsonschema
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.config import settings
from app.genie.llm import LLMError

MODEL_TOOLS = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "track_order",
    "cancel_order",
)


class MCPGatewayError(Exception):
    pass


class MCPToolGateway:
    def __init__(self, bearer_token: str, internal_url: str | None = None):
        self.bearer_token = bearer_token
        self.internal_url = internal_url or settings.mcp_internal_url
        self._stack = None
        self.session = None
        self.schemas: dict[str, dict] = {}
        self.descriptions: dict[str, str] = {}

    async def __aenter__(self):
        self._stack = AsyncExitStack()
        await self._stack.__aenter__()
        try:
            read, write, _ = await self._stack.enter_async_context(streamablehttp_client(
                self.internal_url,
                headers={"Authorization": f"Bearer {self.bearer_token}"},
                timeout=60,
            ))
            self.session = await self._stack.enter_async_context(ClientSession(read, write))
            await self.session.initialize()
            listed = await self.session.list_tools()
            for tool in listed.tools:
                if tool.name in MODEL_TOOLS:
                    self.schemas[tool.name] = tool.inputSchema
                    self.descriptions[tool.name] = tool.description or ""
            return self
        except Exception as exc:
            try:
                await self._stack.__aexit__(*exc_info())
            finally:
                self._stack = None
            raise MCPGatewayError("internal MCP call failed") from exc
        except BaseException:
            try:
                await self._stack.__aexit__(*exc_info())
            finally:
                self._stack = None
            raise

    async def __aexit__(self, exc_type, exc, traceback):
        if self._stack:
            try:
                await self._stack.__aexit__(exc_type, exc, traceback)
            except Exception as exc:
                llm_error = _find_llm_error(exc)
                if llm_error is not None:
                    raise llm_error.with_traceback(llm_error.__traceback__) from None
                raise MCPGatewayError("internal MCP call failed") from exc

    def openai_tools(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": self.descriptions.get(name, f"Twiggy tool: {name}"),
                    "parameters": self.schemas[name],
                },
            }
            for name in MODEL_TOOLS
            if name in self.schemas
        ]

    def validate(self, name: str, arguments: object) -> str | None:
        if name not in MODEL_TOOLS or name not in self.schemas:
            return "tool_not_available"
        if not isinstance(arguments, dict):
            return "invalid_arguments"
        try:
            jsonschema.validate(arguments, self.schemas[name])
        except jsonschema.ValidationError:
            return "invalid_arguments"
        return None

    async def call(self, name: str, arguments: dict) -> dict:
        try:
            result = await self.session.call_tool(name, arguments)
            if result.isError:
                error = _extract_error(result)
                return {
                    "ok": False,
                    "error_code": error.get("code", "tool_error"),
                    "message": error.get("message", "The requested action was blocked."),
                    "data": {"error": error},
                }
            value = getattr(result, "structuredContent", None)
            if value is None:
                value = _extract_json_content(result)
            return {"ok": True, "error_code": None, "message": "", "data": value}
        except Exception as exc:
            raise MCPGatewayError("internal MCP call failed") from exc


def _extract_json_content(result) -> dict:
    for block in getattr(result, "content", []):
        text = getattr(block, "text", "")
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def _find_llm_error(exception: BaseException) -> LLMError | None:
    if isinstance(exception, LLMError):
        return exception
    if isinstance(exception, BaseExceptionGroup):
        for nested in exception.exceptions:
            found = _find_llm_error(nested)
            if found is not None:
                return found
    return None


def _extract_error(result) -> dict:
    content = _extract_json_content(result)
    if isinstance(content.get("error"), dict):
        return content["error"]
    for block in getattr(result, "content", []):
        text = getattr(block, "text", "")
        start = text.find("{")
        if start < 0:
            continue
        try:
            parsed = json.loads(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed.get("error"), dict):
            return parsed["error"]
    return {"code": "tool_error", "message": "The requested action was blocked."}


def compact_result(name: str, value):
    if not isinstance(value, dict):
        return value
    if "error" in value:
        return value
    if name == "search_restaurants":
        rows = value.get("items", [])
        return {
            "items": [
                {
                    key: item.get(key)
                    for key in ("id", "name", "cuisine", "rating", "eta_minutes")
                } | {
                    "matching_dishes": [
                        {key: dish.get(key) for key in (
                            "id", "name", "price", "veg_type", "spice_level", "eta_minutes"
                        )}
                        for dish in item.get("matching_dishes", [])[:3]
                    ]
                }
                for item in rows
            ],
            "total": value.get("total", len(rows)),
        }
    if name == "get_menu":
        return {
            "restaurant": {
                key: value.get("restaurant", {}).get(key)
                for key in ("id", "name", "city", "cuisine", "is_open")
            },
            "dishes": [
                {key: item.get(key) for key in (
                    "id", "name", "price", "veg_type", "spice_level",
                    "allergens", "blocked", "blocked_reason",
                )}
                for item in value.get("dishes", [])[:25]
            ],
        }
    return value


def summarize(name: str, outcome: dict) -> str:
    if not outcome["ok"]:
        message = outcome.get("message") or "The tool blocked that request."
        return message[:180]
    data = outcome.get("data") or {}
    if name == "search_restaurants":
        return f"{len(data.get('items', []))} restaurants found"
    if name == "get_menu":
        return f"{len(data.get('dishes', []))} dishes found"
    if name == "add_to_cart":
        return "Cart updated"
    if name == "view_cart":
        return f"Cart total ₹{data.get('total', 0)}"
    if name == "preview_order":
        return f"Preview ready: ₹{data.get('total', 0)}"
    if name == "track_order":
        return f"Order status: {data.get('status', 'unknown')}"
    if name == "cancel_order":
        return "Order cancelled"
    if name == "place_order":
        return "Order placed"
    return "Tool completed"


def tool_call_id(value: str | None) -> str:
    return value or str(uuid.uuid4())
