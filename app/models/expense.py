"""Business expenses (SQL reporting round).

There was no expense-tracking concept anywhere in the schema before this: a
store had no way to record rent, payroll, marketing spend, or any other
operating cost. This table exists so the Expenses report and Profit & Loss
have something real to compute from, instead of a fabricated number.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ExpenseStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class Expense(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "expenses"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    # Free text rather than an enum: expense categories vary wildly store to
    # store (rent, payroll, marketing, utilities, transport, ...) and a fixed
    # list would either be too narrow or need constant admin upkeep. The
    # report groups by whatever string was typed, same way `Store.
    # business_category` was chosen as free text over an enum in the Enhance
    # round for the same reason.
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_recurring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[ExpenseStatus] = mapped_column(
        Enum(ExpenseStatus, name="expense_status"),
        nullable=False,
        default=ExpenseStatus.APPROVED,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    store: Mapped[Store] = relationship("Store")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_expenses_amount_positive"),
        CheckConstraint("length(currency) = 3", name="ck_expenses_currency_iso"),
        CheckConstraint("length(category) > 0", name="ck_expenses_category_present"),
        Index("ix_expenses_store_id", "store_id"),
        Index("ix_expenses_store_date", "store_id", "expense_date"),
        Index("ix_expenses_store_status", "store_id", "status"),
        Index("ix_expenses_store_category", "store_id", "category"),
    )
