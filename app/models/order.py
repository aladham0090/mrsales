"""Orders (Section 16). Totals are server-computed; snapshots are immutable.

The `(customer_id, idempotency_key)` unique constraint is what actually makes
order creation idempotent — the service's pre-check is only an optimisation, the
constraint is what wins a concurrent race (Section 16 / 47).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import OrderStatus, PaymentMethod
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.order_item import OrderItem
    from app.models.store import Store


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"

    customer_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False
    )
    # Client-supplied, required (Section 16).
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status"), nullable=False, default=OrderStatus.PENDING
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    shipping_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Payment-photo-verification round: CASH keeps today's behaviour (goes
    # straight to "order confirmed" — no verification exists for it). CARD
    # stays a demo stub, same as the POS card path. A WALLET_* method must
    # pass `OrderPaymentVerification` before the customer app treats this
    # order as confirmed; the backend row itself is still created as PENDING
    # immediately either way (Section 16's existing behaviour, unchanged).
    payment_method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, name="payment_method"),
        nullable=False,
        default=PaymentMethod.CASH,
        server_default=PaymentMethod.CASH.value,
    )
    payment_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    customer: Mapped[Customer] = relationship("Customer", back_populates="orders")
    store: Mapped[Store] = relationship("Store", back_populates="orders")
    items: Mapped[list[OrderItem]] = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "customer_id", "idempotency_key", name="uq_orders_customer_idempotency_key"
        ),
        CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_non_negative"),
        CheckConstraint("discount_total >= 0", name="ck_orders_discount_non_negative"),
        CheckConstraint("delivery_fee >= 0", name="ck_orders_delivery_non_negative"),
        CheckConstraint("total >= 0", name="ck_orders_total_non_negative"),
        CheckConstraint("discount_total <= subtotal", name="ck_orders_discount_within_subtotal"),
        # The pricing identity, enforced by the database itself.
        CheckConstraint(
            "total = subtotal - discount_total + delivery_fee",
            name="ck_orders_total_consistent",
        ),
        CheckConstraint("length(idempotency_key) > 0", name="ck_orders_idempotency_key_present"),
        Index("ix_orders_customer_id", "customer_id"),
        Index("ix_orders_store_id", "store_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_session_id", "session_id"),
        Index("ix_orders_store_status", "store_id", "status"),
        Index("ix_orders_created_at", "created_at"),
    )
