"""Customer profile (Section 6). Global to the platform, not store-owned."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.chat_session import ChatSession
    from app.models.order import Order
    from app.models.user import User


class Customer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customers"

    # One customer profile per user: a person shops as exactly one customer.
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # WhatsApp/Telegram connector round: NULL for every ordinary registered
    # customer. Set only for a "shadow" customer auto-created the first time
    # someone messages a store's connector — e.g. "whatsapp:+201234567" or
    # "telegram:987654321" — so the same sender is recognised on their next
    # message without requiring a real platform login. Deliberately separate
    # from `phone` (which a real registered customer may also set on their
    # own profile) so the two identities can never collide.
    connector_identity: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )

    user: Mapped[User] = relationship("User", back_populates="customer")
    chat_sessions: Mapped[list[ChatSession]] = relationship(
        "ChatSession", back_populates="customer"
    )
    orders: Mapped[list[Order]] = relationship("Order", back_populates="customer")

    __table_args__ = (
        UniqueConstraint(
            "connector_identity", name="uq_customers_connector_identity"
        ),
        Index("ix_customers_user_id", "user_id"),
        Index("ix_customers_phone", "phone"),
        Index("ix_customers_is_active", "is_active"),
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() if self.last_name else self.first_name
