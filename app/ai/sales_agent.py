"""SalesAgent — Section 23 / 24.

The tool-calling loop: build the message history, ask the provider for a
response, execute any requested tool calls, feed results back, repeat until
the model returns plain content or `llm_max_tool_iterations` is hit. This is
the only place a tool call is ever executed — the provider never sees a
database connection or the ability to run one directly.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from app.ai.prompts.sales_agent import SALES_AGENT_SYSTEM_PROMPT
from app.ai.providers.base import LLMMessage, LLMProvider, LLMRole, ModelRole
from app.ai.registry import ToolRegistry
from app.ai.tools.base import ToolContext
from app.core.config import settings
from app.core.enums import SenderType
from app.models.chat_message import ChatMessage


class SalesAgent:
    def __init__(self, provider: LLMProvider, registry: ToolRegistry) -> None:
        self._provider = provider
        self._registry = registry

    async def respond(
        self,
        ctx: ToolContext,
        *,
        history: Sequence[ChatMessage],
        new_message: str,
    ) -> str:
        """Run the agent loop for one customer turn and return the reply text.

        `history` is prior persisted messages (oldest first); `new_message`
        is the just-received customer message, not yet in `history`.
        """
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

        # Iteration budget exhausted without a plain-content reply: fail soft.
        return (
            "I'm having trouble finishing that request right now — could you "
            "try again, or ask me something a little more specific?"
        )

    @staticmethod
    def _build_messages(
        history: Sequence[ChatMessage], new_message: str
    ) -> list[LLMMessage]:
        messages: list[LLMMessage] = [
            LLMMessage(role=LLMRole.SYSTEM, content=SALES_AGENT_SYSTEM_PROMPT)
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


def _serialize_result(ok: bool, data: dict) -> str:
    return json.dumps({"ok": ok, **data}, default=str)
