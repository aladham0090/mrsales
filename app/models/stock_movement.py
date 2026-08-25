"""Stock movement ledger.

Every change to `products.stock_quantity` writes a row here, so "why is stock
at 40" is answerable by summing movements rather than trusting a mutable
column. `store_id` is denormalized so reporting queries never join products.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import StockMovementReason
from app.database.base import Base, UUIDPrimaryKeyMixin


class StockMovement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "stock_movements"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reason: Mapped[StockMovementReason] = mapped_column(
        Enum(StockMovementReason, name="stock_movement_reason"), nullable=False
    )
    reference_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    # Snapshot of stock_quantity *after* this movement: the ledger is
    # self-auditing without recomputing the running total.
    resulting_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    # Nullable: a customer order decrements stock with no acting store user.
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index(
            "ix_stock_movements_store_product_created",
            "store_id",
            "product_id",
            "created_at",
        ),
        Index("ix_stock_movements_store_created", "store_id", "created_at"),
        Index("ix_stock_movements_reference", "reference_type", "reference_id"),
    )
