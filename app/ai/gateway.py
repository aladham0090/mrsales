"""AIGateway — Section 23.

The single entry point `ChatService`'s callers use to get an AI reply. Owns:
provider selection (mock vs. real, by `settings.llm_provider`), rate
limiting/circuit breaking around the actual LLM call, running the agent loop,
and persisting both the customer's message and the agent's reply through
`ChatService` so the message log and session-expiry rules stay in one place.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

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
from app.core.exceptions import (
    AIUnavailableException,
    ProductNotFoundException,
    RateLimitException,
)
from app.core.security import AuthContext
from app.repositories.audit_repository import AuditRepository
from app.repositories.chat_repository import ChatMessageRepository, ChatSessionRepository
from app.schemas.chat import ProductCard
from app.services.chat_service import ChatService
from app.services.pricing_service import PricingService
from app.services.product_service import ProductService

_MAX_PRODUCT_CARDS = 4


@dataclass(frozen=True, slots=True)
class ChatReply:
    text: str
    products: list[ProductCard] = field(default_factory=list)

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
    ) -> ChatReply:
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
            agent_reply = await self._agent.respond(
                ctx, history=history, new_message=content
            )
        except (AIUnavailableException, RateLimitException):
            # RateLimitException here is the upstream provider's 429
            # (AI_PROVIDER_RATE_LIMITED from OpenAICompatibleProvider), not
            # one of our own pre-call limits — those raise before this try
            # block. Re-raised as-is so the client sees the specific
            # rate-limit error code and retry_after instead of a generic
            # "unavailable" message, while still counting toward the
            # circuit breaker like any other upstream failure.
            await self._rate_limiter.record_error()
            raise
        except Exception as exc:  # noqa: BLE001 - the gateway must not crash the chat
            await self._rate_limiter.record_error()
            raise AIUnavailableException(
                "The assistant is temporarily unavailable. Please try again shortly."
            ) from exc

        await self._rate_limiter.record_call(customer_id)
        reply = await self._chat.post_agent_message(
            chat_session_id, content=agent_reply.text
        )
        await self._sessions.increment_ai_message_count(chat_session_id)
        await self._audit.record(
            action=AuditAction.AI_MESSAGE_HANDLED,
            actor_user_id=auth.user_id,
            entity_type="chat_session",
            entity_id=chat_session_id,
            metadata={"message_id": str(reply.id)},
            ip_address=ip_address,
        )
        cards = await self._build_product_cards(agent_reply.products)
        await self._session.commit()
        return ChatReply(text=agent_reply.text, products=cards)

    async def _build_product_cards(
        self, raw_products: list[dict]
    ) -> list[ProductCard]:
        """Turns the tool's raw product dicts into cards, attaching a
        best-discount preview per product (Section 24: never invented or
        recomputed by the model - `PricingService` is the only place that
        computes a discount, same as checkout). Capped to the top 4 the spec
        asks for; a lookup failure for one product just drops that card
        rather than failing the whole reply.
        """
        cards: list[ProductCard] = []
        products_service = ProductService(self._session)
        pricing = PricingService(self._session)
        for raw in raw_products[:_MAX_PRODUCT_CARDS]:
            try:
                product_id = uuid.UUID(str(raw["id"]))
                product = await products_service.get_public(product_id)
            except (KeyError, ValueError, ProductNotFoundException):
                continue
            preview = await pricing.preview_best_discount(product)
            discounted_price = str(preview[1]) if preview else None
            cards.append(
                ProductCard(
                    id=product.id,
                    store_id=product.store_id,
                    name=product.name,
                    price=str(product.price),
                    discounted_price=discounted_price,
                    currency=product.currency,
                )
            )
        return cards
