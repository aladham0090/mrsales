"""Store: the tenant (Section 7). Every tenant-owned row traces back here."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import StoreStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.delivery import StoreDeliverySettings
    from app.models.discount import Discount
    from app.models.location import StoreLocation
    from app.models.order import Order
    from app.models.product import Product
    from app.models.store_user import StoreUser
    from app.models.subscription import Subscription
    from app.models.user import User


class Store(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stores"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_name: Mapped[str] = mapped_column(String(200), nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    whatsapp_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[StoreStatus] = mapped_column(
        Enum(StoreStatus, name="store_status"),
        nullable=False,
        default=StoreStatus.PENDING_VERIFICATION,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deactivated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    owner: Mapped[User] = relationship("User", foreign_keys=[owner_user_id])
    store_users: Mapped[list[StoreUser]] = relationship(
        "StoreUser", back_populates="store"
    )
    products: Mapped[list[Product]] = relationship("Product", back_populates="store")
    categories: Mapped[list[Category]] = relationship(
        "Category", back_populates="store"
    )
    locations: Mapped[list[StoreLocation]] = relationship(
        "StoreLocation", back_populates="store"
    )
    discounts: Mapped[list[Discount]] = relationship("Discount", back_populates="store")
    delivery_settings: Mapped[StoreDeliverySettings | None] = relationship(
        "StoreDeliverySettings", back_populates="store", uselist=False
    )
    orders: Mapped[list[Order]] = relationship("Order", back_populates="store")
    subscriptions: Mapped[list[Subscription]] = relationship(
        "Subscription", back_populates="store"
    )

    __table_args__ = (
        Index("ix_stores_owner_user_id", "owner_user_id"),
        Index("ix_stores_status", "status"),
        Index("ix_stores_is_active", "is_active"),
    )

    @property
    def can_transact(self) -> bool:
        """Section 48: only an ACTIVE store accepts new orders."""
        return self.is_active and self.status is StoreStatus.ACTIVE
