"""AIGateway — Section 23.

The single entry point `ChatService`'s callers use to get an AI reply. Owns:
provider selection (mock vs. real, by `settings.llm_provider`), rate
limiting/circuit breaking around the actual LLM call, running the agent loop,
and persisting both the customer's message and the agent's reply through
`ChatService` so the message log and session-expiry rules stay in one place.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.providers.base import LLMProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.rate_limiter import AIRateLimiter
from app.ai.registry import ToolRegistry
from app.ai.sales_agent import SalesAgent
from app.ai.tools.base import ToolContext
from app.core.config import settings
from app.core.enums import AuditAction
from app.core.exceptions import AIUnavailableException
from app.core.security import AuthContext
from app.repositories.audit_repository import AuditRepository
from app.repositories.chat_repository import ChatMessageRepository, ChatSessionRepository
from app.services.chat_service import ChatService

_MESSAGE_HISTORY_WINDOW = 20


def _default_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    return OpenAICompatibleProvider()


class AIGateway:
    def __init__(
        self,
        session: AsyncSession,
        *,
        provider: LLMProvider | None = None,
        rate_limiter: AIRateLimiter | None = None,
    ) -> None:
        self._session = session
        self._chat = ChatService(session)
        self._sessions = ChatSessionRepository(session)
        self._messages = ChatMessageRepository(session)
        self._audit = AuditRepository(session)
        self._provider = provider or _default_provider()
        self._rate_limiter = rate_limiter or AIRateLimiter()
        self._agent = SalesAgent(self._provider, ToolRegistry())

    async def handle_customer_message(
        self,
        auth: AuthContext,
        chat_session_id: uuid.UUID,
        *,
        content: str,
        ip_address: str | None = None,
    ) -> str:
        """Persist the customer's message, run the agent, persist and return
        the reply. Every guard (expiry, rate limits, circuit breaker) runs
        before any LLM call is made."""
        customer_id = auth.require_customer_id()

        session = await self._chat.get_own_session(auth, chat_session_id)
        self._rate_limiter.assert_session_not_exhausted(session.ai_message_count)
        await self._rate_limiter.assert_allowed(
            customer_id, is_verified=auth.is_verified
        )

        history = await self._messages.list_for_session(
            chat_session_id, limit=_MESSAGE_HISTORY_WINDOW
        )
        # Persists as SenderType.CUSTOMER and slides the session's expiry.
        await self._chat.post_customer_message(auth, chat_session_id, content=content)

        ctx = ToolContext(
            session=self._session, auth=auth, chat_session_id=chat_session_id
        )
        try:
            reply_text = await self._agent.respond(
                ctx, history=history, new_message=content
            )
        except AIUnavailableException:
            await self._rate_limiter.record_error()
            raise
        except Exception as exc:  # noqa: BLE001 - the gateway must not crash the chat
            await self._rate_limiter.record_error()
            raise AIUnavailableException(
                "The assistant is temporarily unavailable. Please try again shortly."
            ) from exc

        await self._rate_limiter.record_call(customer_id)
        reply = await self._chat.post_agent_message(chat_session_id, content=reply_text)
        await self._sessions.increment_ai_message_count(chat_session_id)
        await self._audit.record(
            action=AuditAction.AI_MESSAGE_HANDLED,
            actor_user_id=auth.user_id,
            entity_type="chat_session",
            entity_id=chat_session_id,
            metadata={"message_id": str(reply.id)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return reply_text
