"""OpenAICompatibleProvider — wire-format round-trip (Section 23).

No real network call: httpx.AsyncClient is monkeypatched to route through
httpx.MockTransport, so these run offline and fast.
"""
from __future__ import annotations

import json
from functools import partial

import httpx
import pytest

from app.ai.providers.base import LLMMessage, LLMRole, ToolCallRequest
from app.ai.providers.openai_compatible import OpenAICompatibleProvider

pytestmark = pytest.mark.asyncio


def _patch_transport(monkeypatch, handler) -> None:
    """Route every httpx.AsyncClient the provider creates through `handler`,
    without touching production code to add a test-only seam."""
    mock_client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "AsyncClient", mock_client)


async def test_generate_returns_plain_content_reply(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Hello!"}, "finish_reason": "stop"}
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    _patch_transport(monkeypatch, handler)
    provider = OpenAICompatibleProvider(base_url="https://example.test/v1", api_key="k")

    response = await provider.generate([LLMMessage(role=LLMRole.USER, content="hi")])
    assert response.content == "Hello!"
    assert response.finish_reason == "stop"
    assert response.prompt_tokens == 3


async def test_generate_extracts_provider_metadata_from_tool_calls(monkeypatch):
    """Gemini's OpenAI-compat shim attaches extra_content.google.thought_signature
    to a tool call; the provider must capture it so the caller can echo it
    back (see test below) instead of silently dropping it."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": "search_products",
                                        "arguments": '{"query": "bananas"}',
                                    },
                                    "extra_content": {
                                        "google": {"thought_signature": "opaque-sig"}
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {},
            },
        )

    _patch_transport(monkeypatch, handler)
    provider = OpenAICompatibleProvider(base_url="https://example.test/v1", api_key="k")

    response = await provider.generate([LLMMessage(role=LLMRole.USER, content="hi")])
    assert len(response.tool_calls) == 1
    call = response.tool_calls[0]
    assert call.name == "search_products"
    assert call.arguments == {"query": "bananas"}
    assert call.provider_metadata == {
        "extra_content": {"google": {"thought_signature": "opaque-sig"}}
    }


async def test_generate_replays_provider_metadata_on_the_next_turn(monkeypatch):
    """The exact regression this guards: a follow-up call must include
    whatever provider_metadata came back on the tool call, or a provider
    like Gemini rejects the turn (see openai_compatible.py's wire builder)."""

    captured_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "done"}, "finish_reason": "stop"}], "usage": {}},
        )

    _patch_transport(monkeypatch, handler)
    provider = OpenAICompatibleProvider(base_url="https://example.test/v1", api_key="k")

    tool_call = ToolCallRequest(
        id="call-1",
        name="search_products",
        arguments={"query": "bananas"},
        provider_metadata={"extra_content": {"google": {"thought_signature": "opaque-sig"}}},
    )
    messages = [
        LLMMessage(role=LLMRole.USER, content="hi"),
        LLMMessage(role=LLMRole.ASSISTANT, content=None, tool_calls=(tool_call,)),
        LLMMessage(role=LLMRole.TOOL, content="{}", tool_call_id="call-1", name="search_products"),
    ]

    await provider.generate(messages)

    sent_tool_call = captured_payload["messages"][1]["tool_calls"][0]
    assert sent_tool_call["extra_content"] == {"google": {"thought_signature": "opaque-sig"}}
