"""store_users: the store-side identity and role (Section 8)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import Role, SalaryBasis
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store
    from app.models.user import User


class StoreUser(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "store_users"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # --- HR (V1.0.0.7 round 2, Enhance.txt item 8). All three rates are
    # always stored, normalised from whichever one the owner actually typed
    # (`salary_basis` records which): monthly / (days per month) = daily,
    # daily / (hours per standard shift) = hourly. NULL until an owner sets
    # a salary for this person — an employee with no salary set simply has
    # no payroll figure, not a zero one.
    salary_basis: Mapped[SalaryBasis | None] = mapped_column(
        Enum(SalaryBasis, name="salary_basis"), nullable=True
    )
    monthly_salary: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    daily_salary: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    hourly_salary: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    # Manager/owner-entered overtime hours for the current, still-open pay
    # period. Reset to 0 whenever HrService computes a payout (see that
    # service for why this — not a ledger table — is this round's design).
    manual_overtime_hours: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0")
    )

    store: Mapped[Store] = relationship("Store", back_populates="store_users")
    user: Mapped[User] = relationship("User", back_populates="store_users")

    __table_args__ = (
        # A user holds at most one role per store.
        UniqueConstraint("store_id", "user_id", name="uq_store_users_store_user"),
        Index("ix_store_users_store_id", "store_id"),
        Index("ix_store_users_user_id", "user_id"),
        Index("ix_store_users_is_active", "is_active"),
        CheckConstraint(
            "monthly_salary IS NULL OR monthly_salary >= 0",
            name="ck_store_users_monthly_salary_non_negative",
        ),
        CheckConstraint(
            "daily_salary IS NULL OR daily_salary >= 0",
            name="ck_store_users_daily_salary_non_negative",
        ),
        CheckConstraint(
            "hourly_salary IS NULL OR hourly_salary >= 0",
            name="ck_store_users_hourly_salary_non_negative",
        ),
        CheckConstraint(
            "manual_overtime_hours >= 0",
            name="ck_store_users_manual_overtime_non_negative",
        ),
    )

    @property
    def email(self) -> str:
        """Convenience accessor for response schemas; requires `user` to be loaded."""
        return self.user.email
