"""Delivery dispatches (V1.0.0.5).

When a customer places a delivery order (via the AI sales agent or the app),
`OrderDispatchService` creates exactly one `OrderDispatch` row for the store.
The store's delivery agents see it on their queue, claim it, and advance it
PICKED_UP -> DELIVERED. There is no notification subsystem in V1, so the
queue is polled.

One dispatch per order (unique `order_id`), so a retried / idempotent order
create never produces a second dispatch.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import DispatchStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.store import Store


class OrderDispatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "order_dispatches"

    order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The delivery agent who claimed it. SET NULL so a claimed dispatch's
    # history survives the agent leaving.
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[DispatchStatus] = mapped_column(
        Enum(DispatchStatus, name="dispatch_status"),
        nullable=False,
        default=DispatchStatus.PENDING,
    )

    # Snapshot of the order's shipping address at dispatch time.
    shipping_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    picked_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    order: Mapped[Order] = relationship("Order")
    store: Mapped[Store] = relationship("Store")

    __table_args__ = (
        UniqueConstraint("order_id", name="uq_order_dispatches_order_id"),
        Index("ix_order_dispatches_store_status", "store_id", "status"),
        Index(
            "ix_order_dispatches_assigned_status",
            "assigned_user_id",
            "status",
        ),
        Index("ix_order_dispatches_created_at", "created_at"),
    )
