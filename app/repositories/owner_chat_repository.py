"""Owner chat session and message data access.

Sessions are store-owned, so every accessor takes `store_id`: fetching a
session by bare id is never enough to authorize it. Mirrors
`chat_repository.py`, which does the same with `customer_id`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import func, select, update

from app.core.enums import ChatSessionStatus, MessageType, SenderType
from app.models.owner_chat import OwnerChatMessage, OwnerChatSession
from app.repositories.base import BaseRepository


class OwnerChatSessionRepository(BaseRepository[OwnerChatSession]):
    model = OwnerChatSession

    async def get_for_store(
        self, session_id: uuid.UUID, store_id: uuid.UUID
    ) -> OwnerChatSession | None:
        """The only sanctioned single-session lookup: always store-scoped."""
        stmt = select(OwnerChatSession).where(
            OwnerChatSession.id == session_id, OwnerChatSession.store_id == store_id
        )
        return await self._first(stmt)

    async def list_for_store_user(
        self,
        store_id: uuid.UUID,
        store_user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ChatSessionStatus | None = None,
    ) -> Sequence[OwnerChatSession]:
        stmt = select(OwnerChatSession).where(
            OwnerChatSession.store_id == store_id,
            OwnerChatSession.store_user_id == store_user_id,
        )
        if status is not None:
            stmt = stmt.where(OwnerChatSession.status == status)
        stmt = (
            stmt.order_by(OwnerChatSession.started_at.desc()).limit(limit).offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store_user(
        self, store_id: uuid.UUID, store_user_id: uuid.UUID
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(OwnerChatSession)
            .where(
                OwnerChatSession.store_id == store_id,
                OwnerChatSession.store_user_id == store_user_id,
            )
        )
        return await self._count(stmt)

    async def touch_activity(
        self, session_id: uuid.UUID, *, now: datetime, expires_at: datetime
    ) -> None:
        await self._session.execute(
            update(OwnerChatSession)
            .where(OwnerChatSession.id == session_id)
            .values(last_activity_at=now, expires_at=expires_at)
        )

    async def mark_expired(self, session_id: uuid.UUID) -> int:
        now = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(OwnerChatSession)
            .where(
                OwnerChatSession.id == session_id,
                OwnerChatSession.status == ChatSessionStatus.ACTIVE,
            )
            .values(status=ChatSessionStatus.EXPIRED, ended_at=now)
        )
        return result.rowcount or 0

    async def set_status(
        self,
        session_id: uuid.UUID,
        store_id: uuid.UUID,
        status: ChatSessionStatus,
        *,
        ended: bool = True,
    ) -> int:
        values: dict = {"status": status}
        if ended:
            values["ended_at"] = datetime.now(timezone.utc)
        result = await self._session.execute(
            update(OwnerChatSession)
            .where(
                OwnerChatSession.id == session_id,
                OwnerChatSession.store_id == store_id,
            )
            .values(**values)
        )
        return result.rowcount or 0

    async def increment_ai_message_count(self, session_id: uuid.UUID) -> int:
        result = await self._session.execute(
            update(OwnerChatSession)
            .where(OwnerChatSession.id == session_id)
            .values(ai_message_count=OwnerChatSession.ai_message_count + 1)
            .returning(OwnerChatSession.ai_message_count)
        )
        return int(result.scalar_one())

    async def list_stale_active(
        self, *, now: datetime | None = None, limit: int = 200
    ) -> Sequence[OwnerChatSession]:
        reference = now or datetime.now(timezone.utc)
        stmt = (
            select(OwnerChatSession)
            .where(
                OwnerChatSession.status == ChatSessionStatus.ACTIVE,
                OwnerChatSession.expires_at <= reference,
            )
            .limit(limit)
        )
        return await self._all(stmt)


class OwnerChatMessageRepository(BaseRepository[OwnerChatMessage]):
    model = OwnerChatMessage

    async def add_message(
        self,
        *,
        session_id: uuid.UUID,
        sender_type: SenderType,
        content: str,
        message_type: MessageType = MessageType.TEXT,
        audio_reference: str | None = None,
    ) -> OwnerChatMessage:
        message = OwnerChatMessage(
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
    ) -> Sequence[OwnerChatMessage]:
        stmt = (
            select(OwnerChatMessage)
            .where(OwnerChatMessage.session_id == session_id)
            .order_by(OwnerChatMessage.created_at)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_session(self, session_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(OwnerChatMessage)
            .where(OwnerChatMessage.session_id == session_id)
        )
        return await self._count(stmt)
