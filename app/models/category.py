"""Product category (V1.0.0.7).

A category is store-scoped grouping so the owner can organise their catalog
and the cashier's Create Order screen can filter products by category. It is
deactivated, never hard-deleted, so a product's `category_id` and any UI that
references it keep resolving. Deleting (deactivating) a category leaves its
products in place with `category_id` set to NULL.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.store import Store


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "categories"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Soft deletion, same pattern as Product: the row survives so a product's
    # category_id and order history keep resolving.
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Store] = relationship("Store", back_populates="categories")
    products: Mapped[list[Product]] = relationship(
        "Product", back_populates="category"
    )

    __table_args__ = (
        # A category name is unique per store, not globally.
        UniqueConstraint("store_id", "name", name="uq_categories_store_name"),
        Index("ix_categories_store_id", "store_id"),
        Index("ix_categories_store_active", "store_id", "is_active"),
    )
