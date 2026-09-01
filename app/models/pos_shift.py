"""Employee point-of-sale shifts (V1.0.0.5).

An employee opens a shift from the Create Order screen with the (+) button;
the button then reads "End shift" until they close it. On close the report
columns are frozen from the `pos_orders` rung during the shift window so the
store owner can see what each shift produced.

Deliberately POS-only: a shift counts `pos_orders`, never customer `orders`
or delivery work.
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
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ShiftStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class PosShift(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pos_shifts"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The employee who opened the shift ("shift owner"). SET NULL so a shift
    # report survives the staff member leaving.
    employee_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[ShiftStatus] = mapped_column(
        Enum(ShiftStatus, name="shift_status"),
        nullable=False,
        default=ShiftStatus.RUNNING,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Report snapshot — written once, on close.
    orders_total: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    orders_completed: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    orders_voided: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    gross_sales: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    net_sales: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="EGP"
    )

    store: Mapped[Store] = relationship("Store")

    __table_args__ = (
        # One open shift per employee per store — DB-enforced so a double tap
        # on "Start shift" cannot create two.
        Index(
            "uq_pos_shifts_one_open_per_employee",
            "store_id",
            "employee_user_id",
            unique=True,
            postgresql_where=text("status = 'RUNNING'"),
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_pos_shifts_ended_after_started",
        ),
        CheckConstraint(
            "orders_total >= 0", name="ck_pos_shifts_orders_total_non_negative"
        ),
        CheckConstraint(
            "orders_completed >= 0",
            name="ck_pos_shifts_orders_completed_non_negative",
        ),
        CheckConstraint(
            "orders_voided >= 0",
            name="ck_pos_shifts_orders_voided_non_negative",
        ),
        CheckConstraint(
            "gross_sales >= 0", name="ck_pos_shifts_gross_non_negative"
        ),
        CheckConstraint("net_sales >= 0", name="ck_pos_shifts_net_non_negative"),
        Index("ix_pos_shifts_store_status", "store_id", "status"),
        Index("ix_pos_shifts_store_started_at", "store_id", "started_at"),
        Index("ix_pos_shifts_employee_user_id", "employee_user_id"),
    )
