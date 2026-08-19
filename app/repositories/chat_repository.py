"""Chat session and message data access — Sections 14, 15.

Sessions are customer-owned, not store-owned, so every accessor takes
`customer_id`: fetching a session by bare id is never enough to authorize it.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import func, select, update

from app.core.enums import ChatSessionStatus, MessageType, SenderType
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.repositories.base import BaseRepository


class ChatSessionRepository(BaseRepository[ChatSession]):
    model = ChatSession

    async def get_for_customer(
        self, session_id: uuid.UUID, customer_id: uuid.UUID
    ) -> ChatSession | None:
        """The only sanctioned single-session lookup: always customer-scoped."""
        stmt = select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.customer_id == customer_id
        )
        return await self._first(stmt)

    async def list_for_customer(
        self,
        customer_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ChatSessionStatus | None = None,
    ) -> Sequence[ChatSession]:
        stmt = select(ChatSession).where(ChatSession.customer_id == customer_id)
        if status is not None:
            stmt = stmt.where(ChatSession.status == status)
        stmt = stmt.order_by(ChatSession.started_at.desc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def count_for_customer(self, customer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ChatSession)
            .where(ChatSession.customer_id == customer_id)
        )
        return await self._count(stmt)

    async def touch_activity(
        self, session_id: uuid.UUID, *, now: datetime, expires_at: datetime
    ) -> None:
        """Slide the inactivity window forward (Section 14)."""
        await self._session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(last_activity_at=now, expires_at=expires_at)
        )

    async def mark_expired(self, session_id: uuid.UUID) -> int:
        """Transition an ACTIVE-but-stale session to EXPIRED, idempotently."""
        now = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(ChatSession)
            .where(
                ChatSession.id == session_id,
                ChatSession.status == ChatSessionStatus.ACTIVE,
            )
            .values(status=ChatSessionStatus.EXPIRED, ended_at=now)
        )
        return result.rowcount or 0

    async def set_status(
        self,
        session_id: uuid.UUID,
        customer_id: uuid.UUID,
        status: ChatSessionStatus,
        *,
        ended: bool = True,
    ) -> int:
        values: dict = {"status": status}
        if ended:
            values["ended_at"] = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(ChatSession)
            .where(
                ChatSession.id == session_id, ChatSession.customer_id == customer_id
            )
            .values(**values)
        )
        return result.rowcount or 0

    async def set_selected_store(
        self, session_id: uuid.UUID, customer_id: uuid.UUID, store_id: uuid.UUID | None
    ) -> int:
        result = await self._session.execute(
            update(ChatSession)
            .where(
                ChatSession.id == session_id, ChatSession.customer_id == customer_id
            )
            .values(selected_store_id=store_id)
        )
        return result.rowcount or 0

    async def increment_ai_message_count(self, session_id: uuid.UUID) -> int:
        """Atomic per-session AI counter (Section 42). Returns the new value."""
        result = await self._session.execute(
            update(ChatSession)
            .where(ChatSession.id == session_id)
            .values(ai_message_count=ChatSession.ai_message_count + 1)
            .returning(ChatSession.ai_message_count)
        )
        return int(result.scalar_one())

    async def list_stale_active(
        self, *, now: datetime | None = None, limit: int = 200
    ) -> Sequence[ChatSession]:
        """Sessions the background sweeper should expire (Section 41)."""
        reference = now or datetime.now(timezone.utc)
        stmt = (
            select(ChatSession)
            .where(
                ChatSession.status == ChatSessionStatus.ACTIVE,
                ChatSession.expires_at <= reference,
            )
            .limit(limit)
        )
        return await self._all(stmt)


class ChatMessageRepository(BaseRepository[ChatMessage]):
    model = ChatMessage

    async def add_message(
        self,
        *,
        session_id: uuid.UUID,
        sender_type: SenderType,
        content: str,
        message_type: MessageType = MessageType.TEXT,
        audio_reference: str | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            session_id=session_id,
            sender_type=sender_type,
            message_type=message_type,
            content=content,
            audio_reference=audio_reference,
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def list_for_session(
        self, session_id: uuid.UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def list_recent_for_session(
        self, session_id: uuid.UUID, *, limit: int = 20
    ) -> Sequence[ChatMessage]:
        """Newest-first window used to build LLM conversation context."""
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
        )
        return await self._all(stmt)

    async def count_for_session(self, session_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ChatMessage)
            .where(ChatMessage.session_id == session_id)
        )
        return await self._count(stmt)
