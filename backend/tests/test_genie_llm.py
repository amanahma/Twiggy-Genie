import asyncio
import json

import httpx
import pytest

from app.genie.llm import GroqLLM, LLMError


def _sse(*payloads):
    return "".join(f"data: {json.dumps(payload)}\n\n" for payload in payloads) + "data: [DONE]\n\n"


def _collect(llm, messages=None, tools=None):
    async def run():
        return [event async for event in llm.stream(messages or [], tools or [])]
    return asyncio.run(run())


def test_default_groq_model_is_gpt_oss(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert Settings(_env_file=None).groq_model == "openai/gpt-oss-120b"


def test_groq_streams_text_tool_deltas_and_usage(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_model", "openai/gpt-oss-120b")
    response_body = _sse(
        {"choices": [{"delta": {"content": "Hello "}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "search_", "arguments": "{\"limit\":"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "restaurants", "arguments": "3}"}}]}}]},
        {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 5}},
    )
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, text=response_body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = GroqLLM(client)
    tools = [{
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "parameters": {"type": "object", "properties": {}},
        },
    }]
    events = _collect(llm, [{"role": "user", "content": "hello"}], tools)
    asyncio.run(client.aclose())
    assert requests[0]["model"] == "openai/gpt-oss-120b"
    assert requests[0]["stream"] is True
    assert requests[0]["tool_choice"] == "auto"
    assert requests[0]["tools"] == tools
    assert events[0] == {"type": "token", "text": "Hello "}
    call = next(event for event in events if event["type"] == "tool_call")
    assert call["name"] == "search_restaurants"
    assert call["arguments"] == {"limit": 3}
    assert llm.usage == {"prompt_tokens": 12, "completion_tokens": 5}


def test_groq_retries_429_using_retry_after(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    waits = []
    async def fake_sleep(value):
        waits.append(value)
    monkeypatch.setattr("app.genie.llm.asyncio.sleep", fake_sleep)
    responses = iter([
        httpx.Response(429, headers={"retry-after": "4"}, text="slow down"),
        httpx.Response(200, text=_sse({"choices": [{"delta": {"content": "ok"}}]})),
    ])
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: next(responses)))
    llm = GroqLLM(client)
    events = _collect(llm)
    asyncio.run(client.aclose())
    assert waits == [4.0]
    assert events == [{"type": "token", "text": "ok"}]


def test_groq_retries_tool_use_failed_once(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    requests = []
    def handler(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(400, text='{"error":{"code":"tool_use_failed"}}')
        return httpx.Response(200, text=_sse({"choices": [{"delta": {"content": "fixed"}}]}))
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    llm = GroqLLM(client)
    events = _collect(llm)
    asyncio.run(client.aclose())
    assert events == [{"type": "token", "text": "fixed"}]
    assert len(requests) == 2
    assert requests[1]["messages"][-1]["content"] == "Call tools with valid JSON arguments."


def test_groq_missing_key_is_explicit(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "groq_api_key", None)
    with pytest.raises(LLMError) as error:
        _collect(GroqLLM())
    assert error.value.code == "llm_not_configured"


@pytest.mark.parametrize(
    ("status_code", "body", "attempts", "expected_code"),
    [
        (401, '{"error":{"message":"secret-provider-detail"}}', 1, "llm_unauthorized"),
        (404, '{"error":{"message":"secret-provider-detail"}}', 1, "llm_model_unavailable"),
        (400, '{"error":{"code":"model_decommissioned"}}', 1, "llm_model_unavailable"),
        (429, '{"error":{"message":"secret-provider-detail"}}', 4, "llm_rate_limited"),
        (503, '{"error":{"message":"secret-provider-detail"}}', 4, "llm_unavailable"),
        (400, '{"error":{"code":"tool_use_failed"}}', 2, "llm_tool_format"),
    ],
)
def test_groq_http_errors_are_classified_without_returning_provider_details(
    monkeypatch, status_code, body, attempts, expected_code
):
    from app.config import settings

    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")
    async def no_wait(_seconds):
        return None

    monkeypatch.setattr("app.genie.llm.asyncio.sleep", no_wait)
    remaining = [httpx.Response(status_code, text=body) for _ in range(attempts)]
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: remaining.pop(0))
    )
    with pytest.raises(LLMError) as error:
        _collect(GroqLLM(client))
    asyncio.run(client.aclose())
    assert error.value.code == expected_code
    assert "secret-provider-detail" not in error.value.message
    assert "test-api-key" not in error.value.message


def test_groq_rejects_malformed_tool_arguments_explicitly(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "groq_api_key", "test-api-key")
    response_body = _sse({
        "choices": [{"delta": {"tool_calls": [{
            "index": 0,
            "function": {"name": "search_restaurants", "arguments": "{"},
        }]}}],
    })
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, text=response_body))
    )

    with pytest.raises(LLMError) as error:
        _collect(GroqLLM(client))

    asyncio.run(client.aclose())
    assert error.value.code == "llm_tool_format"
    assert "test-api-key" not in error.value.message


def test_mcp_gateway_wraps_transport_failures():
    from app.genie.gateway import MCPGatewayError, MCPToolGateway

    class FailedSession:
        async def call_tool(self, *_args, **_kwargs):
            raise RuntimeError("transport failure")

    gateway = MCPToolGateway("test-token", "http://127.0.0.1:8000/mcp")
    gateway.session = FailedSession()

    async def call():
        await gateway.call("view_cart", {})

    with pytest.raises(MCPGatewayError):
        asyncio.run(call())
