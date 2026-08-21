"""ChatService — Section 14.

Session expiry is server-set and server-enforced on every message, never
frontend-trusted. Each message slides `last_activity_at`/`expires_at`
forward by `CHAT_SESSION_INACTIVITY_MINUTES`. A read of an expired ACTIVE
session transitions it to EXPIRED and rejects the write — correctness does
not depend on the background sweeper (`ChatSessionRepository.list_stale_active`)
running; the sweeper is only an optimisation that avoids the amortized 404 on
the next request.

Message generation itself (calling an LLM, running AI tools) is out of scope
here — that is the AI gateway's job (ARCHITECTURE.md section 23), deliberately
deferred. This service only owns the session lifecycle and the message log,
so `post_customer_message` and `post_agent_message` are the two write paths
the gateway is expected to call around its own model call.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import AuditAction, ChatSessionStatus, MessageType, SenderType
from app.core.exceptions import (
    SessionExpiredException,
    SessionNotFoundException,
    StoreNotFoundException,
)
from app.core.security import AuthContext
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.repositories.audit_repository import AuditRepository
from app.repositories.chat_repository import ChatMessageRepository, ChatSessionRepository
from app.repositories.store_repository import StoreRepository


class ChatService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._sessions = ChatSessionRepository(session)
        self._messages = ChatMessageRepository(session)
        self._stores = StoreRepository(session)
        self._audit = AuditRepository(session)

    # --- lifecycle ------------------------------------------------------------

    async def start_session(
        self, auth: AuthContext, *, ip_address: str | None = None
    ) -> ChatSession:
        customer_id = auth.require_customer_id()
        now = datetime.now(timezone.utc)
        session = ChatSession(
            customer_id=customer_id,
            started_at=now,
            last_activity_at=now,
            expires_at=self._compute_expiry(now),
            status=ChatSessionStatus.ACTIVE,
        )
        await self._sessions.add_and_flush(session)
        await self._audit.record(
            action=AuditAction.CHAT_SESSION_STARTED,
            actor_user_id=auth.user_id,
            entity_type="chat_session",
            entity_id=session.id,
            ip_address=ip_address,
        )
        await self._session.commit()
        return session

    async def get_own_session(
        self, auth: AuthContext, session_id: uuid.UUID
    ) -> ChatSession:
        """Reads also enforce expiry: a stale ACTIVE session is flipped to
        EXPIRED here, not just by the background sweeper."""
        return await self._get_live_or_expire(auth.require_customer_id(), session_id)

    async def list_own_sessions(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ChatSessionStatus | None = None,
    ) -> tuple[Sequence[ChatSession], int]:
        customer_id = auth.require_customer_id()
        rows = await self._sessions.list_for_customer(
            customer_id, limit=limit, offset=offset, status=status
        )
        total = await self._sessions.count_for_customer(customer_id)
        return rows, total

    async def end_own_session(
        self,
        auth: AuthContext,
        session_id: uuid.UUID,
        *,
        status: ChatSessionStatus = ChatSessionStatus.COMPLETED,
        ip_address: str | None = None,
    ) -> None:
        customer_id = auth.require_customer_id()
        rowcount = await self._sessions.set_status(session_id, customer_id, status)
        if rowcount == 0:
            raise SessionNotFoundException()
        await self._audit.record(
            action=AuditAction.CHAT_SESSION_ENDED,
            actor_user_id=auth.user_id,
            entity_type="chat_session",
            entity_id=session_id,
            metadata={"status": status.value},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def select_store(
        self, auth: AuthContext, session_id: uuid.UUID, store_id: uuid.UUID | None
    ) -> None:
        """Attach (or clear) which store this session is shopping in."""
        await self.get_own_session(auth, session_id)  # 404s / expiry-checks first
        if store_id is not None:
            store = await self._stores.get_active(store_id)
            if store is None:
                raise StoreNotFoundException()
        await self._sessions.set_selected_store(
            session_id, auth.require_customer_id(), store_id
        )
        await self._session.commit()

    # --- messages ---------------------------------------------------------

    async def post_customer_message(
        self,
        auth: AuthContext,
        session_id: uuid.UUID,
        *,
        content: str,
        message_type: MessageType = MessageType.TEXT,
        audio_reference: str | None = None,
    ) -> ChatMessage:
        """A customer speaking. Slides the inactivity window forward."""
        session = await self.get_own_session(auth, session_id)
        message = await self._messages.add_message(
            session_id=session.id,
            sender_type=SenderType.CUSTOMER,
            content=content,
            message_type=message_type,
            audio_reference=audio_reference,
        )
        await self._slide_activity(session.id)
        await self._session.commit()
        return message

    async def post_agent_message(
        self,
        session_id: uuid.UUID,
        *,
        content: str,
        message_type: MessageType = MessageType.TEXT,
        audio_reference: str | None = None,
    ) -> ChatMessage:
        """The AI/agent side. No customer auth: called by the gateway after it
        has already validated the session via `get_own_session`."""
        message = await self._messages.add_message(
            session_id=session_id,
            sender_type=SenderType.AI_AGENT,
            content=content,
            message_type=message_type,
            audio_reference=audio_reference,
        )
        await self._slide_activity(session_id)
        await self._session.commit()
        return message

    async def list_messages(
        self,
        auth: AuthContext,
        session_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[ChatMessage]:
        await self.get_own_session(auth, session_id)
        return await self._messages.list_for_session(
            session_id, limit=limit, offset=offset
        )

    # --- internals ------------------------------------------------------------

    async def _get_live_or_expire(
        self, customer_id: uuid.UUID, session_id: uuid.UUID
    ) -> ChatSession:
        session = await self._sessions.get_for_customer(session_id, customer_id)
        if session is None:
            raise SessionNotFoundException()
        if session.status is ChatSessionStatus.ACTIVE and session.is_expired():
            await self._sessions.mark_expired(session_id)
            await self._session.commit()
            await self._session.refresh(session)
        if session.status is not ChatSessionStatus.ACTIVE:
            raise SessionExpiredException(
                "This chat session is no longer active",
                error_code="CHAT_SESSION_NOT_ACTIVE",
            )
        return session

    async def _slide_activity(self, session_id: uuid.UUID) -> None:
        now = datetime.now(timezone.utc)
        await self._sessions.touch_activity(
            session_id, now=now, expires_at=self._compute_expiry(now)
        )

    @staticmethod
    def _compute_expiry(reference: datetime) -> datetime:
        return reference + timedelta(minutes=settings.chat_session_inactivity_minutes)
