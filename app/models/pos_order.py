"""In-store point-of-sale orders (V1.0.0.4).

A cashier rings up a walk-in sale from the store's own products. Deliberately
a **separate table from `orders`**: a POS sale has no customer, no delivery,
no chat session, and its own lifecycle, so `orders` and every code path that
assumes a customer stays untouched.

Money is never trusted from the client: `PosOrderService` prices the cart with
`PricingService.quote_cart` and copies the result here. Line items snapshot
name/price the same way `OrderItem` does so a later product edit cannot
rewrite a receipt.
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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import PaymentMethod, PosOrderStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class PosOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pos_orders"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The store user who rang up the sale. SET NULL so a receipt survives a
    # staff member leaving.
    cashier_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    # V1.0.0.5: the cashier's open POS shift at ring-up time, if any. NULL
    # when no shift was open. SET NULL keeps the receipt if the shift row is
    # ever removed. The shift report joins on this.
    shift_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("pos_shifts.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Per-store human-facing sequence (1, 2, 3 ...). Allocated on completion.
    receipt_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Client-generated. Makes a retried "confirm" tap return the same order
    # rather than ringing up a duplicate sale.
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)

    status: Mapped[PosOrderStatus] = mapped_column(
        Enum(PosOrderStatus, name="pos_order_status"),
        nullable=False,
        default=PosOrderStatus.PENDING,
    )
    payment_method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, name="payment_method"), nullable=False
    )

    # Server-computed money (from PricingService), copied verbatim.
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Store] = relationship("Store")
    items: Mapped[list[PosOrderItem]] = relationship(
        "PosOrderItem",
        back_populates="pos_order",
        cascade="all, delete-orphan",
        order_by="PosOrderItem.created_at",
    )

    __table_args__ = (
        UniqueConstraint(
            "store_id", "receipt_number", name="uq_pos_orders_store_receipt_number"
        ),
        UniqueConstraint(
            "store_id",
            "idempotency_key",
            name="uq_pos_orders_store_idempotency_key",
        ),
        CheckConstraint(
            "length(idempotency_key) > 0",
            name="ck_pos_orders_idempotency_key_present",
        ),
        CheckConstraint("subtotal >= 0", name="ck_pos_orders_subtotal_non_negative"),
        CheckConstraint(
            "discount_total >= 0", name="ck_pos_orders_discount_non_negative"
        ),
        CheckConstraint("total >= 0", name="ck_pos_orders_total_non_negative"),
        CheckConstraint(
            "discount_total <= subtotal", name="ck_pos_orders_discount_within_subtotal"
        ),
        CheckConstraint(
            "total = subtotal - discount_total", name="ck_pos_orders_total_consistent"
        ),
        CheckConstraint(
            "receipt_number IS NULL OR receipt_number > 0",
            name="ck_pos_orders_receipt_number_positive",
        ),
        Index("ix_pos_orders_store_id", "store_id"),
        Index("ix_pos_orders_store_status", "store_id", "status"),
        Index("ix_pos_orders_created_at", "created_at"),
        Index("ix_pos_orders_shift_id", "shift_id"),
    )


class PosOrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pos_order_items"

    pos_order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("pos_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    # RESTRICT: a product on a receipt must not vanish.
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # SQL reporting round: same purpose as OrderItem.cost_price_snapshot — the
    # supplier cost at ring-up time, for real POS-side COGS in Profit & Loss.
    # NULL for receipts rung up before this column existed or with no cost on
    # file; P&L excludes NULL rows from COGS rather than assuming zero.
    cost_price_snapshot: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )

    pos_order: Mapped[PosOrder] = relationship("PosOrder", back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pos_order_items_quantity_positive"),
        CheckConstraint(
            "unit_price_snapshot >= 0", name="ck_pos_order_items_price_non_negative"
        ),
        CheckConstraint(
            "discount_snapshot >= 0", name="ck_pos_order_items_discount_non_negative"
        ),
        CheckConstraint(
            "line_total >= 0", name="ck_pos_order_items_line_total_non_negative"
        ),
        CheckConstraint(
            "line_total = (unit_price_snapshot * quantity) - discount_snapshot",
            name="ck_pos_order_items_line_total_consistent",
        ),
        CheckConstraint(
            "cost_price_snapshot IS NULL OR cost_price_snapshot >= 0",
            name="ck_pos_order_items_cost_non_negative",
        ),
        Index("ix_pos_order_items_pos_order_id", "pos_order_id"),
        Index("ix_pos_order_items_product_id", "product_id"),
    )
