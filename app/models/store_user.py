"""store_users: the store-side identity and role (Section 8)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import Role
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

    store: Mapped[Store] = relationship("Store", back_populates="store_users")
    user: Mapped[User] = relationship("User", back_populates="store_users")

    __table_args__ = (
        # A user holds at most one role per store.
        UniqueConstraint("store_id", "user_id", name="uq_store_users_store_user"),
        Index("ix_store_users_store_id", "store_id"),
        Index("ix_store_users_user_id", "user_id"),
        Index("ix_store_users_is_active", "is_active"),
    )

    @property
    def email(self) -> str:
        """Convenience accessor for response schemas; requires `user` to be loaded."""
        return self.user.email
