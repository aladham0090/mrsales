"""Store: the tenant (Section 7). Every tenant-owned row traces back here."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import StoreStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.batch import Batch
    from app.models.category import Category
    from app.models.combo import Combo
    from app.models.delivery import StoreDeliverySettings
    from app.models.discount import Discount
    from app.models.item import Item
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
    # V1.0.0.7 round 2: free-text business category ("electronics", "clothing",
    # ...), set by the store owner. Lets the sales agent's SQL tools filter
    # `WHERE business_category = ...` instead of scanning every store, and
    # keeps the LLM from spending tokens re-deriving what kind of store this
    # is on every turn. Deliberately free text, not an enum: the owner picks
    # their own wording rather than being boxed into a fixed platform list.
    business_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Free-text portfolio the sales agent reads before selling on this store's
    # behalf: what it stocks/does, and — just as importantly — what it does
    # NOT do (the owner's own example: an electronics store that repairs
    # devices but not RAM/CPUs). Unbounded prose, not a structured field, so
    # the owner can describe genuine nuance the schema cannot anticipate.
    portfolio_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # V1.0.0.7 round 2: how many days after an order/POS sale is placed the
    # store and the customer may still cancel/void it. NULL = no time limit
    # (the pre-existing behaviour — every store keeps working exactly as
    # before until an owner opts into a window).
    cancellation_window_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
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
    items: Mapped[list[Item]] = relationship("Item", back_populates="store")
    batches: Mapped[list[Batch]] = relationship("Batch", back_populates="store")
    combos: Mapped[list[Combo]] = relationship("Combo", back_populates="store")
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
        Index("ix_stores_business_category", "business_category"),
        CheckConstraint(
            "cancellation_window_days IS NULL OR cancellation_window_days > 0",
            name="ck_stores_cancellation_window_positive",
        ),
    )

    @property
    def can_transact(self) -> bool:
        """Section 48: only an ACTIVE store accepts new orders."""
        return self.is_active and self.status is StoreStatus.ACTIVE

    def is_within_cancellation_window(self, placed_at: datetime) -> bool:
        """True when an order/sale placed at `placed_at` may still be
        cancelled or voided. No configured window means no time limit."""
        if self.cancellation_window_days is None:
            return True
        deadline = placed_at + timedelta(days=self.cancellation_window_days)
        return datetime.now(timezone.utc) <= deadline
