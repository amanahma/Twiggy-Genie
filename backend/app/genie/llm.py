import asyncio
import json
import time
from collections.abc import AsyncIterator
from email.utils import parsedate_to_datetime

import httpx

from app.config import settings


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


class GroqLLM:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.model = settings.groq_model

    async def stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[dict]:
        if not settings.groq_api_key:
            raise LLMError("llm_not_configured", "Genie is not configured yet.")

        owns_client = self.client is None
        client = self.client or httpx.AsyncClient(
            timeout=httpx.Timeout(connect=30, read=30, write=30, pool=30)
        )
        nudge_used = False
        tries = 0
        request_messages = list(messages)
        try:
            while True:
                try:
                    async with client.stream(
                        "POST",
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                        json={
                            "model": settings.groq_model,
                            "messages": request_messages,
                            "tools": tools,
                            "tool_choice": "auto",
                            "temperature": 0.2,
                            "max_tokens": 700,
                            "stream": True,
                            "stream_options": {"include_usage": True},
                        },
                    ) as response:
                        if response.status_code == 429 or 500 <= response.status_code < 600:
                            tries += 1
                            if tries > 3:
                                code = "llm_rate_limited" if response.status_code == 429 else "llm_unavailable"
                                raise LLMError(code, "Genie is temporarily unavailable. Please try again.")
                            wait = _retry_after(response.headers.get("retry-after"))
                            if wait is None:
                                wait = min(2 ** (tries - 1), 20)
                            await asyncio.sleep(min(wait, 20))
                            continue
                        if response.status_code >= 400:
                            if response.status_code == 401:
                                raise LLMError(
                                    "llm_unauthorized",
                                    "Genie could not authenticate with the language model.",
                                )
                            body = await response.aread()
                            body_lower = body.lower()
                            if (
                                response.status_code == 404
                                or b"model_decommissioned" in body_lower
                                or b"model not found" in body_lower
                                or b"model_not_found" in body_lower
                                or b"decommission" in body_lower
                            ):
                                raise LLMError(
                                    "llm_model_unavailable",
                                    "The configured language model is unavailable. Check GROQ_MODEL.",
                                )
                            if b"tool_use_failed" in body and not nudge_used:
                                request_messages = request_messages + [{
                                    "role": "system",
                                    "content": "Call tools with valid JSON arguments.",
                                }]
                                nudge_used = True
                                continue
                            if b"tool_use_failed" in body:
                                raise LLMError("llm_tool_format", "Genie could not format a tool request safely.")
                            raise LLMError("llm_unavailable", "Genie is temporarily unavailable. Please try again.")

                        tool_calls: dict[int, dict] = {}
                        async for line in response.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            raw = line[5:].strip()
                            if raw == "[DONE]":
                                break
                            try:
                                chunk = json.loads(raw)
                            except json.JSONDecodeError:
                                continue
                            usage = chunk.get("usage")
                            if usage:
                                self.usage = {
                                    "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                                    "completion_tokens": int(usage.get("completion_tokens") or 0),
                                }
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            content = delta.get("content")
                            if content:
                                yield {"type": "token", "text": content}
                            for item in delta.get("tool_calls") or []:
                                index = item.get("index", 0)
                                current = tool_calls.setdefault(index, {
                                    "id": "", "name": "", "arguments": ""
                                })
                                if item.get("id"):
                                    current["id"] = item["id"]
                                function = item.get("function") or {}
                                current["name"] += function.get("name") or ""
                                current["arguments"] += function.get("arguments") or ""
                        for index in sorted(tool_calls):
                            call = tool_calls[index]
                            try:
                                call["arguments"] = json.loads(call["arguments"] or "{}")
                            except json.JSONDecodeError as exc:
                                raise LLMError(
                                    "llm_tool_format",
                                    "Genie could not safely read the model's tool request.",
                                ) from exc
                            yield {"type": "tool_call", **call}
                        return
                except httpx.TimeoutException as exc:
                    raise LLMError("llm_unavailable", "Genie took too long to respond. Please try again.") from exc
                except httpx.HTTPError as exc:
                    raise LLMError("llm_unavailable", "Genie is temporarily unavailable. Please try again.") from exc
        finally:
            if owns_client:
                await client.aclose()


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0, float(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return None
