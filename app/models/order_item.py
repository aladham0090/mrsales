"""Order items (Section 16).

Snapshot columns exist so a later product rename/reprice cannot rewrite history.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.order import Order


class OrderItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT: a product referenced by history must not vanish (Section 49).
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # SQL reporting round: the product's per-unit supplier cost at the moment
    # of sale, so Profit & Loss can compute real COGS instead of joining
    # today's (possibly since-changed) cost price. NULL for every order
    # placed before this column existed, and for a sale with no cost on file
    # at all (no supplier link) — the P&L report excludes NULL rows from COGS
    # rather than treating them as zero cost, which would overstate profit.
    cost_price_snapshot: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )

    order: Mapped[Order] = relationship("Order", back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint("unit_price_snapshot >= 0", name="ck_order_items_price_non_negative"),
        CheckConstraint("discount_snapshot >= 0", name="ck_order_items_discount_non_negative"),
        CheckConstraint("line_total >= 0", name="ck_order_items_line_total_non_negative"),
        CheckConstraint(
            "cost_price_snapshot IS NULL OR cost_price_snapshot >= 0",
            name="ck_order_items_cost_non_negative",
        ),
        CheckConstraint(
            "line_total = (unit_price_snapshot * quantity) - discount_snapshot",
            name="ck_order_items_line_total_consistent",
        ),
        Index("ix_order_items_order_id", "order_id"),
        Index("ix_order_items_product_id", "product_id"),
    )
