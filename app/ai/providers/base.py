"""LLM provider abstraction (Section 23 / 43).

`LLMProvider` is the only interface the rest of the AI gateway depends on.
Concrete providers (mock, OpenAI-compatible) are interchangeable behind it,
selected by `settings.llm_provider` — nothing else in the codebase imports a
concrete provider class directly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class LLMRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ModelRole(StrEnum):
    """Section 43: cheap model for extraction, capable model for conversation.

    Callers pick a role, never a concrete model name — the mapping to an
    actual model id lives in config, so swapping vendors changes one place.
    """

    FAST = "fast"
    REASONING = "reasoning"


@dataclass(frozen=True, slots=True)
class ToolCallRequest:
    """One tool invocation the model is asking for.

    `provider_metadata` carries opaque, provider-specific fields that must be
    echoed back verbatim on the next turn's assistant message for that
    provider to accept the tool result (e.g. Gemini's `thought_signature`,
    required or its OpenAI-compatible endpoint 400s on the follow-up call).
    Providers that need nothing extra leave it empty.
    """

    id: str
    name: str
    arguments: dict[str, Any]
    provider_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ImagePart:
    """One inline image attached to a USER message (payment-photo-verification
    round). `data` is the raw image bytes, base64-encoded on the wire by the
    provider — never a URL, since a customer's payment photo is never
    publicly hosted."""

    data: bytes
    media_type: str  # e.g. "image/jpeg", "image/png"


@dataclass(frozen=True, slots=True)
class LLMMessage:
    role: LLMRole
    content: str | None = None
    # Present only on a USER message that attaches an image (e.g. asking the
    # model to examine a payment screenshot). Every existing caller
    # (SalesAgent, OwnerAgent) leaves this empty and is completely
    # unaffected — it is additive, not a replacement for `content`.
    images: tuple[ImagePart, ...] = field(default_factory=tuple)
    # Present only on an ASSISTANT message that requested tool calls.
    tool_calls: tuple[ToolCallRequest, ...] = field(default_factory=tuple)
    # Present only on a TOOL message: which call this result answers.
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """A tool's advertised contract, in provider-agnostic form.

    `parameters` is a JSON Schema object (from a Pydantic model's
    `model_json_schema()`), so the same spec compiles to whichever wire
    format a given provider expects.
    """

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True, slots=True)
class LLMResponse:
    content: str | None
    tool_calls: tuple[ToolCallRequest, ...] = field(default_factory=tuple)
    finish_reason: str = "stop"
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMProvider(ABC):
    """Section 23. Every provider must be safe to call with no tools and no
    network (the mock) as well as against a real hosted model."""

    @abstractmethod
    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[ToolSpec] | None = None,
        model_role: ModelRole = ModelRole.REASONING,
    ) -> LLMResponse: ...
