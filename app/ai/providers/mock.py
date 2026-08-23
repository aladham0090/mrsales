"""MockLLMProvider — Section 23.

Deterministic, scripted, no network and no API key. This is what makes the
whole agent loop testable: a test hands the provider a fixed script of
responses (plain replies or tool calls) and asserts on what the agent does
with them, independent of any real vendor's behavior or availability.

Default (no script configured) behaviour is a simple keyword router so the
gateway is exercisable end-to-end (e.g. via `LLM_PROVIDER=mock` in dev) without
writing a script for every message.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.ai.providers.base import (
    LLMMessage,
    LLMProvider,
    LLMResponse,
    ModelRole,
    ToolCallRequest,
    ToolSpec,
)


class MockLLMProvider(LLMProvider):
    def __init__(self, script: Sequence[LLMResponse] | None = None) -> None:
        """`script`: responses returned in order, one per `generate()` call.
        Once exhausted, falls back to the default keyword router."""
        self._script = list(script) if script else []
        self._script_index = 0
        self.calls: list[dict] = []

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[ToolSpec] | None = None,
        model_role: ModelRole = ModelRole.REASONING,
    ) -> LLMResponse:
        self.calls.append(
            {"messages": list(messages), "tools": tools, "model_role": model_role}
        )
        if self._script_index < len(self._script):
            response = self._script[self._script_index]
            self._script_index += 1
            return response
        return self._default_reply(messages, tools)

    def _default_reply(
        self, messages: list[LLMMessage], tools: list[ToolSpec] | None
    ) -> LLMResponse:
        last_user = next(
            (m.content or "" for m in reversed(messages) if m.role.value == "user"),
            "",
        )
        lowered = last_user.lower()
        tool_names = {t.name for t in (tools or [])}
        already_searched = any(m.role.value == "tool" for m in messages)

        if (
            not already_searched
            and "search_products" in tool_names
            and any(kw in lowered for kw in ("looking for", "search", "find", "have"))
        ):
            return LLMResponse(
                content=None,
                tool_calls=(
                    ToolCallRequest(
                        id="mock-call-1",
                        name="search_products",
                        arguments={"query": last_user[:200]},
                    ),
                ),
            )
        if already_searched:
            return LLMResponse(
                content=(
                    "Here's what I found — let me know if you'd like more "
                    "details on anything or want to check today's deals."
                )
            )
        return LLMResponse(
            content=(
                "Thanks for reaching out! I can help you find products, check "
                "prices, and place an order. What are you looking for today?"
            )
        )
