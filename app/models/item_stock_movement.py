"""Item stock movement ledger.

Exact mirror of `StockMovement`, scoped to `items` instead of `products`: every
change to `items.stock_quantity` writes a row here (manual receipt/adjustment,
or consumption by a batch production, which is `reference_type="batch_production"`).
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


class ItemStockMovement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "item_stock_movements"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("items.id", ondelete="CASCADE"),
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
    resulting_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index(
            "ix_item_stock_movements_store_item_created",
            "store_id",
            "item_id",
            "created_at",
        ),
        Index("ix_item_stock_movements_store_created", "store_id", "created_at"),
        Index("ix_item_stock_movements_reference", "reference_type", "reference_id"),
    )
