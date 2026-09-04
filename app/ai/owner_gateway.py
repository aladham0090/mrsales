"""OwnerAIGateway — the store-owner counterpart of `AIGateway`.

Same responsibilities and same ordering of guards: provider selection, rate
limiting/circuit breaking before any LLM call, the agent loop, and persisting
both sides of the exchange through `OwnerChatService` so session-expiry rules
stay in one place.

Rate limits are keyed on the acting `store_user_id`, so one staff member
cannot exhaust the whole store's budget.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.owner_agent import OwnerAgent
from app.ai.owner_registry import OwnerToolRegistry
from app.ai.providers.base import LLMProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.rate_limiter import AIRateLimiter
from app.ai.tools.owner_base import OwnerToolContext
from app.core.config import settings
from app.core.enums import AuditAction
from app.core.exceptions import AIUnavailableException, RateLimitException
from app.core.security import AuthContext
from app.repositories.audit_repository import AuditRepository
from app.repositories.owner_chat_repository import (
    OwnerChatMessageRepository,
    OwnerChatSessionRepository,
)
from app.services.owner_chat_service import OwnerChatService

_MESSAGE_HISTORY_WINDOW = 20


def _default_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    return OpenAICompatibleProvider()


class OwnerAIGateway:
    def __init__(
        self,
        session: AsyncSession,
        *,
        provider: LLMProvider | None = None,
        rate_limiter: AIRateLimiter | None = None,
    ) -> None:
        self._session = session
        self._chat = OwnerChatService(session)
        self._sessions = OwnerChatSessionRepository(session)
        self._messages = OwnerChatMessageRepository(session)
        self._audit = AuditRepository(session)
        self._provider = provider or _default_provider()
        self._rate_limiter = rate_limiter or AIRateLimiter()
        self._agent = OwnerAgent(self._provider, OwnerToolRegistry())

    async def handle_owner_message(
        self,
        auth: AuthContext,
        chat_session_id: uuid.UUID,
        *,
        content: str,
        ip_address: str | None = None,
    ) -> str:
        """Persist the owner's message, run the agent, persist and return the
        reply. Every guard runs before any LLM call is made."""
        store_id, store_user_id = auth.require_store_context()

        session = await self._chat.get_own_session(auth, chat_session_id)
        self._rate_limiter.assert_session_not_exhausted(session.ai_message_count)
        await self._rate_limiter.assert_allowed(
            store_user_id, is_verified=auth.is_verified
        )

        history = await self._messages.list_for_session(
            chat_session_id, limit=_MESSAGE_HISTORY_WINDOW
        )
        await self._chat.post_owner_message(auth, chat_session_id, content=content)

        ctx = OwnerToolContext(
            session=self._session, auth=auth, chat_session_id=chat_session_id
        )
        try:
            reply_text = await self._agent.respond(
                ctx, history=history, new_message=content
            )
        except (AIUnavailableException, RateLimitException):
            await self._rate_limiter.record_error()
            raise
        except Exception as exc:  # noqa: BLE001 - the gateway must not crash the chat
            await self._rate_limiter.record_error()
            raise AIUnavailableException(
                "The assistant is temporarily unavailable. Please try again shortly."
            ) from exc

        await self._rate_limiter.record_call(store_user_id)
        reply = await self._chat.post_agent_message(
            chat_session_id, content=reply_text
        )
        await self._sessions.increment_ai_message_count(chat_session_id)
        await self._audit.record(
            action=AuditAction.OWNER_AI_MESSAGE_HANDLED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="owner_chat_session",
            entity_id=chat_session_id,
            metadata={"message_id": str(reply.id)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return reply_text
