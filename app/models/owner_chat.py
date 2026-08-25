"""Owner chat sessions and messages.

A deliberate parallel to `chat_sessions`/`chat_messages` rather than a shared
table with a nullable customer/store discriminator: the customer/store_user
split is a security boundary (ARCHITECTURE.md section 4), and collapsing the
two would reintroduce exactly the context-mixing that boundary forbids. Expiry
discipline is the same as the customer side (Section 14).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ChatSessionStatus, MessageType, SenderType
from app.database.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    pass


class OwnerChatSession(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "owner_chat_sessions"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    # The individual staff member; the store is the tenant scope.
    store_user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("store_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[ChatSessionStatus] = mapped_column(
        Enum(ChatSessionStatus, name="chat_session_status"),
        nullable=False,
        default=ChatSessionStatus.ACTIVE,
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ai_message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    messages: Mapped[list[OwnerChatMessage]] = relationship(
        "OwnerChatMessage",
        back_populates="session",
        order_by="OwnerChatMessage.created_at",
    )

    __table_args__ = (
        Index("ix_owner_chat_sessions_store_id", "store_id"),
        Index("ix_owner_chat_sessions_store_user_id", "store_user_id"),
        Index("ix_owner_chat_sessions_expires_at", "expires_at"),
        Index("ix_owner_chat_sessions_store_status", "store_id", "status"),
    )

    def is_expired(self, *, now: datetime | None = None) -> bool:
        reference = now or datetime.now(timezone.utc)
        return self.expires_at <= reference

    @property
    def is_usable(self) -> bool:
        return self.status is ChatSessionStatus.ACTIVE and not self.is_expired()


class OwnerChatMessage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "owner_chat_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("owner_chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_type: Mapped[SenderType] = mapped_column(
        Enum(SenderType, name="sender_type"), nullable=False
    )
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, name="message_type"),
        nullable=False,
        default=MessageType.TEXT,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    audio_reference: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    session: Mapped[OwnerChatSession] = relationship(
        "OwnerChatSession", back_populates="messages"
    )

    __table_args__ = (
        Index("ix_owner_chat_messages_session_id", "session_id"),
        Index("ix_owner_chat_messages_session_created", "session_id", "created_at"),
    )
