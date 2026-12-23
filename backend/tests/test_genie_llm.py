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


def test_groq_streams_text_tool_deltas_and_usage(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    response_body = _sse(
        {"choices": [{"delta": {"content": "Hello "}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "search_", "arguments": "{\"limit\":"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "restaurants", "arguments": "3}"}}]}}]},
        {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 5}},
    )
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=response_body)))
    llm = GroqLLM(client)
    events = _collect(llm, [{"role": "user", "content": "hello"}], [])
    asyncio.run(client.aclose())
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
