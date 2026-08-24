"""OpenAICompatibleProvider — Section 23 / 43.

Talks to any OpenAI-Chat-Completions-compatible endpoint (OpenAI itself, or a
compatible gateway reachable at `settings.llm_base_url`, which is how a
provider like NVIDIA NIM's OpenAI-compatible API would be wired in later —
this class does not hard-code a vendor). Selected only when
`LLM_PROVIDER != "mock"`; requires `settings.llm_api_key`.
"""

from __future__ import annotations

import json
import uuid

import httpx

from app.ai.providers.base import (
    LLMMessage,
    LLMProvider,
    LLMResponse,
    ModelRole,
    ToolCallRequest,
    ToolSpec,
)
from app.core.config import settings
from app.core.exceptions import AIUnavailableException


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self._base_url = (base_url or settings.llm_base_url).rstrip("/")
        self._api_key = api_key or settings.llm_api_key
        self._timeout = timeout_seconds or settings.llm_request_timeout_seconds

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[ToolSpec] | None = None,
        model_role: ModelRole = ModelRole.REASONING,
    ) -> LLMResponse:
        if not self._api_key:
            raise AIUnavailableException(
                "The assistant is not configured (missing LLM API key)",
                error_code="AI_NOT_CONFIGURED",
            )
        model = (
            settings.llm_model_fast
            if model_role is ModelRole.FAST
            else settings.llm_model_reasoning
        )
        payload: dict = {
            "model": model,
            "messages": [_to_wire_message(m) for m in messages],
        }
        if tools:
            payload["tools"] = [_to_wire_tool(t) for t in tools]

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AIUnavailableException(
                "The assistant is temporarily unavailable. Please try again shortly.",
                error_code="AI_PROVIDER_ERROR",
            ) from exc

        return _from_wire_response(body)


def _to_wire_message(message: LLMMessage) -> dict:
    wire: dict = {"role": message.role.value}
    if message.content is not None:
        wire["content"] = message.content
    if message.tool_calls:
        wire["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(call.arguments),
                },
                **call.provider_metadata,
            }
            for call in message.tool_calls
        ]
    if message.tool_call_id:
        wire["tool_call_id"] = message.tool_call_id
    if message.name:
        wire["name"] = message.name
    return wire


def _to_wire_tool(tool: ToolSpec) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _from_wire_response(body: dict) -> LLMResponse:
    try:
        choice = body["choices"][0]
        message = choice["message"]
        usage = body.get("usage", {})
    except (KeyError, IndexError) as exc:
        raise AIUnavailableException(
            "The assistant returned an unexpected response",
            error_code="AI_PROVIDER_ERROR",
        ) from exc

    tool_calls = tuple(
        ToolCallRequest(
            id=call.get("id") or f"call-{uuid.uuid4().hex[:8]}",
            name=call["function"]["name"],
            arguments=_safe_parse_arguments(call["function"].get("arguments")),
            provider_metadata=_extract_tool_call_metadata(call),
        )
        for call in message.get("tool_calls") or []
    )
    return LLMResponse(
        content=message.get("content"),
        tool_calls=tool_calls,
        finish_reason=choice.get("finish_reason", "stop"),
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
    )


_STANDARD_TOOL_CALL_KEYS = {"id", "type", "function"}


def _extract_tool_call_metadata(call: dict) -> dict:
    """Any wire fields beyond the standard id/type/function shape.

    Real OpenAI never sends anything extra here, so this is an empty dict for
    it; Gemini's `extra_content.google.thought_signature` is the motivating
    case (see ToolCallRequest.provider_metadata).
    """
    return {k: v for k, v in call.items() if k not in _STANDARD_TOOL_CALL_KEYS}


def _safe_parse_arguments(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}
