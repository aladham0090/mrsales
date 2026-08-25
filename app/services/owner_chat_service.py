"""OwnerChatService — the store-owner counterpart of `ChatService`.

Built around `auth.require_store_context()` instead of `require_customer_id()`.
The duplication with `ChatService` is deliberate: collapsing the two into one
parametrized service would reintroduce the context-mixing that
ARCHITECTURE.md section 4 forbids, and the customer path must stay unable to
reach store data (and vice versa) by construction rather than by an `if`.

Session-expiry discipline is identical to the customer side (Section 14):
server-set, server-enforced on every read, slid forward by each message.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import AuditAction, ChatSessionStatus, MessageType, SenderType
from app.core.exceptions import SessionExpiredException, SessionNotFoundException
from app.core.security import AuthContext
from app.models.owner_chat import OwnerChatMessage, OwnerChatSession
from app.repositories.audit_repository import AuditRepository
from app.repositories.owner_chat_repository import (
    OwnerChatMessageRepository,
    OwnerChatSessionRepository,
)


class OwnerChatService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._sessions = OwnerChatSessionRepository(session)
        self._messages = OwnerChatMessageRepository(session)
        self._audit = AuditRepository(session)

    # --- lifecycle ----------------------------------------------------------

    async def start_session(
        self, auth: AuthContext, *, ip_address: str | None = None
    ) -> OwnerChatSession:
        store_id, store_user_id = auth.require_store_context()
        now = datetime.now(timezone.utc)
        session = OwnerChatSession(
            store_id=store_id,
            store_user_id=store_user_id,
            started_at=now,
            last_activity_at=now,
            expires_at=self._compute_expiry(now),
            status=ChatSessionStatus.ACTIVE,
        )
        await self._sessions.add_and_flush(session)
        await self._audit.record(
            action=AuditAction.OWNER_CHAT_SESSION_STARTED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="owner_chat_session",
            entity_id=session.id,
            ip_address=ip_address,
        )
        await self._session.commit()
        return session

    async def get_own_session(
        self, auth: AuthContext, session_id: uuid.UUID
    ) -> OwnerChatSession:
        """Reads also enforce expiry: a stale ACTIVE session is flipped to
        EXPIRED here, not just by a background sweeper."""
        store_id, _ = auth.require_store_context()
        return await self._get_live_or_expire(store_id, session_id)

    async def list_own_sessions(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: ChatSessionStatus | None = None,
    ) -> tuple[Sequence[OwnerChatSession], int]:
        store_id, store_user_id = auth.require_store_context()
        rows = await self._sessions.list_for_store_user(
            store_id, store_user_id, limit=limit, offset=offset, status=status
        )
        total = await self._sessions.count_for_store_user(store_id, store_user_id)
        return rows, total

    async def end_own_session(
        self,
        auth: AuthContext,
        session_id: uuid.UUID,
        *,
        status: ChatSessionStatus = ChatSessionStatus.COMPLETED,
        ip_address: str | None = None,
    ) -> None:
        store_id, _ = auth.require_store_context()
        rowcount = await self._sessions.set_status(session_id, store_id, status)
        if rowcount == 0:
            raise SessionNotFoundException()
        await self._audit.record(
            action=AuditAction.OWNER_CHAT_SESSION_ENDED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="owner_chat_session",
            entity_id=session_id,
            metadata={"status": status.value},
            ip_address=ip_address,
        )
        await self._session.commit()

    # --- messages -----------------------------------------------------------

    async def post_owner_message(
        self,
        auth: AuthContext,
        session_id: uuid.UUID,
        *,
        content: str,
        message_type: MessageType = MessageType.TEXT,
        audio_reference: str | None = None,
    ) -> OwnerChatMessage:
        """A store user speaking. Slides the inactivity window forward.

        Persisted as `SenderType.STORE`, so the owner transcript is
        distinguishable from a customer one at the row level.
        """
        session = await self.get_own_session(auth, session_id)
        message = await self._messages.add_message(
            session_id=session.id,
            sender_type=SenderType.STORE,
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
    ) -> OwnerChatMessage:
        """The AI side. No auth argument: called by the gateway after it has
        already validated the session via `get_own_session`."""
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
    ) -> Sequence[OwnerChatMessage]:
        await self.get_own_session(auth, session_id)
        return await self._messages.list_for_session(
            session_id, limit=limit, offset=offset
        )

    # --- internals ----------------------------------------------------------

    async def _get_live_or_expire(
        self, store_id: uuid.UUID, session_id: uuid.UUID
    ) -> OwnerChatSession:
        session = await self._sessions.get_for_store(session_id, store_id)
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
