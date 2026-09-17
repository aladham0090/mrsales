"""OwnerAgent — the store-owner reporting agent.

Thin reuse of the same tool-calling loop shape as `SalesAgent`: that class is
already generic over provider and registry, and no customer-specific logic
lives in the loop itself, only in the tools and the system prompt. What differs
here is the prompt, the tool registry, and the context type — so this agent is
structurally unable to call a customer tool.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from app.ai.owner_registry import OwnerToolRegistry
from app.ai.prompts.owner_agent import OWNER_AGENT_SYSTEM_PROMPT
from app.ai.providers.base import LLMMessage, LLMProvider, LLMRole, ModelRole
from app.ai.tools.owner_base import OwnerToolContext
from app.core.config import settings
from app.core.enums import SenderType
from app.models.owner_chat import OwnerChatMessage


class OwnerAgent:
    def __init__(self, provider: LLMProvider, registry: OwnerToolRegistry) -> None:
        self._provider = provider
        self._registry = registry

    async def respond(
        self,
        ctx: OwnerToolContext,
        *,
        history: Sequence[OwnerChatMessage],
        new_message: str,
    ) -> str:
        """Run the agent loop for one owner turn and return the reply text."""
        messages = self._build_messages(history, new_message)
        tools = self._registry.specs()

        for _ in range(settings.llm_max_tool_iterations):
            response = await self._provider.generate(
                messages, tools=tools, model_role=ModelRole.REASONING
            )
            if not response.tool_calls:
                return response.content or (
                    "Sorry, I didn't quite catch that — could you rephrase?"
                )

            messages.append(
                LLMMessage(
                    role=LLMRole.ASSISTANT,
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )
            for call in response.tool_calls:
                result = await self._registry.dispatch(ctx, call.name, call.arguments)
                messages.append(
                    LLMMessage(
                        role=LLMRole.TOOL,
                        content=_serialize_result(result.ok, result.data),
                        tool_call_id=call.id,
                        name=call.name,
                    )
                )

        return (
            "I'm having trouble finishing that request right now — could you "
            "try again, or ask me something a little more specific?"
        )

    @staticmethod
    def _build_messages(
        history: Sequence[OwnerChatMessage], new_message: str
    ) -> list[LLMMessage]:
        messages: list[LLMMessage] = [
            LLMMessage(role=LLMRole.SYSTEM, content=OWNER_AGENT_SYSTEM_PROMPT)
        ]
        for entry in history:
            role = (
                LLMRole.ASSISTANT
                if entry.sender_type is SenderType.AI_AGENT
                else LLMRole.USER
            )
            messages.append(LLMMessage(role=role, content=entry.content))
        messages.append(LLMMessage(role=LLMRole.USER, content=new_message))
        return messages


_PREVIEW_ROW_LIMIT = 5
_PREVIEW_COLUMN_LIMIT = 5


def _serialize_result(ok: bool, data: dict) -> str:
    """Enhance.txt item 6: a report the assistant fetches can be large (the
    new stock-filter lists in particular). Rather than spend tokens quoting
    hundreds of rows back to the LLM, any list-shaped field is capped to its
    first 5 entries — each capped to its first 5 fields, if it's a row of
    columns — with a note that the full report is available as a download.
    The AI never recomputes these numbers (`app/schemas/report.py`), so
    truncating what it *sees* cannot make it invent what it does not."""
    return json.dumps({"ok": ok, **_truncate_for_preview(data)}, default=str)


def _truncate_for_preview(data: dict) -> dict:
    truncated = dict(data)
    for key, value in data.items():
        if isinstance(value, list) and len(value) > _PREVIEW_ROW_LIMIT:
            preview = [_truncate_row(row) for row in value[:_PREVIEW_ROW_LIMIT]]
            truncated[key] = preview
            truncated[f"{key}_truncated"] = True
            truncated[f"{key}_total_count"] = len(value)
            truncated[f"{key}_note"] = (
                f"Showing the first {_PREVIEW_ROW_LIMIT} of {len(value)} rows. "
                "Tell the customer/owner the full report can be downloaded "
                "(Excel or PDF) from the matching report screen for the rest."
            )
    return truncated


def _truncate_row(row: object) -> object:
    if isinstance(row, dict) and len(row) > _PREVIEW_COLUMN_LIMIT:
        keys = list(row.keys())[:_PREVIEW_COLUMN_LIMIT]
        return {k: row[k] for k in keys}
    return row
