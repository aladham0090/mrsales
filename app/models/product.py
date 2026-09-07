"""Product (Section 9) and ProductImage (Section 10).

No discounted price is persisted here: pricing is computed by PricingService.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.store import Store


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    # Optional grouping (V1.0.0.7). SET NULL on category delete so removing a
    # category never removes its products.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    unit_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("1")
    )
    unit_name: Mapped[str] = mapped_column(String(32), nullable=False, default="piece")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Soft deletion (Section 49): historical order items keep referencing this row.
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- stock. The only place current stock lives; `stock_movements` is the
    # ledger explaining how it got here.
    stock_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0"), server_default="0"
    )
    low_stock_threshold: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 3), nullable=True
    )
    reorder_point: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    # Escape hatch for made-to-order items: the order flow skips stock checks.
    track_inventory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    store: Mapped[Store] = relationship("Store", back_populates="products")
    category: Mapped[Category | None] = relationship(
        "Category", back_populates="products"
    )
    images: Mapped[list[ProductImage]] = relationship(
        "ProductImage", back_populates="product", order_by="ProductImage.sort_order"
    )

    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
        CheckConstraint("unit_quantity > 0", name="ck_products_unit_quantity_positive"),
        CheckConstraint("length(currency) = 3", name="ck_products_currency_iso"),
        # Final line of defense for the atomic decrement, same philosophy as
        # the discount `current_uses` check.
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_non_negative"),
        CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="ck_products_low_stock_non_negative",
        ),
        CheckConstraint(
            "reorder_point IS NULL OR reorder_point >= 0",
            name="ck_products_reorder_point_non_negative",
        ),
        # SKU is unique per store, not globally: two stores may share a SKU.
        UniqueConstraint("store_id", "sku", name="uq_products_store_sku"),
        Index("ix_products_store_id", "store_id"),
        Index("ix_products_sku", "sku"),
        Index("ix_products_is_active", "is_active"),
        Index("ix_products_store_active", "store_id", "is_active"),
        Index("ix_products_category_id", "category_id"),
    )

    @property
    def is_available(self) -> bool:
        return self.is_active and self.deleted_at is None


class ProductImage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "product_images"

    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    # URL/key only. Binaries live in object storage (Section 10).
    storage_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    product: Mapped[Product] = relationship("Product", back_populates="images")

    __table_args__ = (
        CheckConstraint("sort_order >= 0", name="ck_product_images_sort_order"),
        Index("ix_product_images_product_id", "product_id"),
    )
