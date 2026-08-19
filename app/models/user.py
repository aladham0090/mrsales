"""User: the authentication identity only (Section 5).

Deliberately holds no shopping or store data — identity separation (Section 6)
lives in the `customers` / `store_users` rows that reference this one.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.store_user import StoreUser


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    customer: Mapped[Customer | None] = relationship(
        "Customer", back_populates="user", uselist=False
    )
    store_users: Mapped[list[StoreUser]] = relationship(
        "StoreUser", back_populates="user"
    )

    __table_args__ = (
        # Emails are stored lowercased by the service; enforce shape minimally here.
        CheckConstraint("length(email) >= 3", name="ck_users_email_length"),
        CheckConstraint("length(password_hash) > 0", name="ck_users_password_present"),
        Index("ix_users_email", "email"),
        Index("ix_users_phone", "phone"),
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User id={self.id} active={self.is_active}>"
