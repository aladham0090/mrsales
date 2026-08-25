"""Suppliers and the product/supplier link.

A supplier is store-scoped configuration, never hard-deleted (`is_active`
follows the product/store soft-deactivation pattern). `product_suppliers`
records the *current* cost price for a pairing; a purchase order snapshots its
own `unit_cost`, so a later price change here never rewrites history.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product


class Supplier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "suppliers"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    # e.g. "net 30" -> 30.
    payment_terms_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    product_links: Mapped[list[ProductSupplier]] = relationship(
        "ProductSupplier", back_populates="supplier"
    )

    __table_args__ = (
        CheckConstraint(
            "payment_terms_days IS NULL OR payment_terms_days >= 0",
            name="ck_suppliers_payment_terms_non_negative",
        ),
        Index("ix_suppliers_store_id", "store_id"),
        Index("ix_suppliers_store_active", "store_id", "is_active"),
    )


class ProductSupplier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Which supplier(s) a product can be purchased from, and at what cost."""

    __tablename__ = "product_suppliers"

    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
    )
    cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # The supplier used when reordering without naming one explicitly.
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    supplier: Mapped[Supplier] = relationship(
        "Supplier", back_populates="product_links"
    )
    product: Mapped[Product] = relationship("Product")

    __table_args__ = (
        UniqueConstraint(
            "product_id", "supplier_id", name="uq_product_suppliers_product_supplier"
        ),
        CheckConstraint("cost_price >= 0", name="ck_product_suppliers_cost_non_negative"),
        Index("ix_product_suppliers_product_id", "product_id"),
        Index("ix_product_suppliers_supplier_id", "supplier_id"),
    )
