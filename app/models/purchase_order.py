"""Purchase orders: the financial header, its line items, and a payment ledger.

Two invariants are encoded here with a DB `CHECK` as the last line of defense,
the same philosophy as the discount `current_uses` counter:

  * `amount_paid` can never exceed `total_cost` (no overpayment);
  * `quantity_received` can never exceed `quantity_ordered` (no over-receipt).

`remaining_amount` is a generated column, so "total minus paid" is computed by
the database and cannot drift from its inputs.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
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

from app.core.enums import PurchaseOrderPaymentStatus, PurchaseOrderStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.supplier import Supplier


class PurchaseOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "purchase_orders"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT: a supplier with purchase orders cannot be hard-deleted.
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    po_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[PurchaseOrderStatus] = mapped_column(
        Enum(PurchaseOrderStatus, name="purchase_order_status"),
        nullable=False,
        default=PurchaseOrderStatus.DRAFT,
    )
    payment_status: Mapped[PurchaseOrderPaymentStatus] = mapped_column(
        Enum(PurchaseOrderPaymentStatus, name="purchase_order_payment_status"),
        nullable=False,
        default=PurchaseOrderPaymentStatus.UNPAID,
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    tax_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    # Only ever mutated via record_payment(), never assigned directly.
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    # DB-computed so it can never disagree with its inputs.
    remaining_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        Computed("total_cost - amount_paid", persisted=True),
        nullable=False,
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    supplier: Mapped[Supplier] = relationship("Supplier")
    items: Mapped[list[PurchaseOrderItem]] = relationship(
        "PurchaseOrderItem",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
    )
    payments: Mapped[list[PurchaseOrderPayment]] = relationship(
        "PurchaseOrderPayment",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("store_id", "po_number", name="uq_purchase_orders_store_number"),
        CheckConstraint(
            "subtotal >= 0 AND tax_total >= 0 AND total_cost >= 0",
            name="ck_purchase_orders_amounts_non_negative",
        ),
        # Final line of defense against overpayment.
        CheckConstraint(
            "amount_paid >= 0 AND amount_paid <= total_cost",
            name="ck_purchase_orders_paid_within_total",
        ),
        CheckConstraint(
            "total_cost = subtotal + tax_total",
            name="ck_purchase_orders_total_consistent",
        ),
        Index("ix_purchase_orders_store_id", "store_id"),
        Index("ix_purchase_orders_store_status", "store_id", "status"),
        Index("ix_purchase_orders_store_supplier", "store_id", "supplier_id"),
        Index("ix_purchase_orders_store_due_date", "store_id", "due_date"),
    )


class PurchaseOrderItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "purchase_order_items"

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_ordered: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    quantity_received: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0")
    )
    # Snapshotted at creation: a later cost change never rewrites history, same
    # principle as `unit_price_snapshot` on order_items.
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    purchase_order: Mapped[PurchaseOrder] = relationship(
        "PurchaseOrder", back_populates="items"
    )

    __table_args__ = (
        CheckConstraint(
            "quantity_ordered > 0", name="ck_purchase_order_items_quantity_positive"
        ),
        # Final line of defense against over-receipt.
        CheckConstraint(
            "quantity_received >= 0 AND quantity_received <= quantity_ordered",
            name="ck_purchase_order_items_received_within_ordered",
        ),
        CheckConstraint("unit_cost >= 0", name="ck_purchase_order_items_cost_non_negative"),
        CheckConstraint(
            "line_total >= 0", name="ck_purchase_order_items_line_total_non_negative"
        ),
        Index("ix_purchase_order_items_purchase_order_id", "purchase_order_id"),
        Index("ix_purchase_order_items_product_id", "product_id"),
    )


class PurchaseOrderPayment(UUIDPrimaryKeyMixin, Base):
    """A ledger, so "when was each payment made" is answerable — a single
    `amount_paid` column alone cannot answer it."""

    __tablename__ = "purchase_order_payments"

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Free text for v1: no payment gateway in this pass, matching the existing
    # PaymentProvider stub deferral.
    method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    purchase_order: Mapped[PurchaseOrder] = relationship(
        "PurchaseOrder", back_populates="payments"
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_purchase_order_payments_amount_positive"),
        Index("ix_purchase_order_payments_purchase_order_id", "purchase_order_id"),
    )
