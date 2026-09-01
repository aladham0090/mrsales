"""Store cash-pool ledger (V1.0.0.4).

Append-only, like `stock_movements`: the store's "amount pool" is
`SUM(signed amount)` over these rows, never a mutable column. A completed POS
sale writes one IN row for its total; voiding that sale writes a compensating
OUT row. Both cash and wallet completions credit the pool — the pool is total
takings, not just the physical drawer (owner decision, 2026-08-31).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import CashMovementDirection, CashMovementSource
from app.database.base import Base, UUIDPrimaryKeyMixin


class StoreCashMovement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "store_cash_movements"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Always positive; `direction` carries the sign.
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    direction: Mapped[CashMovementDirection] = mapped_column(
        Enum(CashMovementDirection, name="cash_movement_direction"), nullable=False
    )
    source: Mapped[CashMovementSource] = mapped_column(
        Enum(CashMovementSource, name="cash_movement_source"), nullable=False
    )
    pos_order_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("pos_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_store_cash_movements_amount_positive"),
        Index(
            "ix_store_cash_movements_store_created", "store_id", "created_at"
        ),
        Index("ix_store_cash_movements_pos_order_id", "pos_order_id"),
    )

    @property
    def signed_amount(self) -> Decimal:
        return (
            self.amount
            if self.direction is CashMovementDirection.IN
            else -self.amount
        )
