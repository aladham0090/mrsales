"""Tool contract — Section 24.

Every tool is a Pydantic model (the LLM's arguments, `extra="forbid"`) plus a
handler. Two invariants hold for every tool in this package, enforced by
construction rather than by convention:

1. **The LLM's arguments are untrusted input.** They are validated against
   the strict Pydantic schema before the handler ever runs; a malformed or
   unexpected field fails validation rather than reaching a service.
2. **Authorization is never delegated to the LLM.** `ToolContext` carries the
   server-side `AuthContext` and `session_id`, both resolved from the
   authenticated chat session before the agent loop starts. A tool's argument
   schema has no `customer_id`/`store_id`/`session_id` field — there is
   nowhere for the LLM to put one even if it tried.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers.base import ToolSpec
from app.core.security import AuthContext
from app.repositories.chat_repository import ChatSessionRepository


class ToolArgs(BaseModel):
    """Base for every tool's argument schema. Strict by construction."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Server-resolved identity and session, injected around every call —
    never accepted as a tool argument."""

    session: AsyncSession
    auth: AuthContext
    chat_session_id: UUID

    async def selected_store_id(self) -> UUID | None:
        """Which store this chat session is currently shopping in, per
        `ChatSession.selected_store_id` — never taken from a tool argument."""
        chat_session = await ChatSessionRepository(self.session).get_for_customer(
            self.chat_session_id, self.auth.require_customer_id()
        )
        return chat_session.selected_store_id if chat_session else None


@dataclass(frozen=True, slots=True)
class ToolResult:
    """What a tool hands back to the model. `ok=False` still returns a
    message the model can relay — a business rejection is not a crash."""

    ok: bool
    data: dict[str, Any]

    @classmethod
    def success(cls, **data: Any) -> ToolResult:
        return cls(ok=True, data=data)

    @classmethod
    def failure(cls, message: str, **data: Any) -> ToolResult:
        return cls(ok=False, data={"error": message, **data})


class Tool(ABC):
    """One agent-callable capability. Subclasses set `name`/`description`/
    `args_model` and implement `run`."""

    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[ToolArgs]]

    @classmethod
    def spec(cls) -> ToolSpec:
        return ToolSpec(
            name=cls.name,
            description=cls.description,
            parameters=cls.args_model.model_json_schema(),
        )

    @classmethod
    def parse_arguments(cls, raw: dict[str, Any]) -> ToolArgs:
        """Raises pydantic.ValidationError on anything malformed or
        unexpected — the caller (ToolRegistry) turns that into a ToolResult
        failure rather than letting it propagate as a crash."""
        return cls.args_model.model_validate(raw)

    @abstractmethod
    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult: ...


__all__ = ["Tool", "ToolArgs", "ToolContext", "ToolResult", "ValidationError"]
