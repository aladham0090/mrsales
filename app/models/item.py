"""Item (Items/Batches/Combos round).

An Item is a raw material a store stocks for internal use only (e.g. tomato,
vinegar, mushrooms) — it is never sold directly to a customer and can never
carry a discount. Its only purpose is to be consumed as a `BatchItem` recipe
line. Deliberately the same shape as `Product`'s stock fields (own
`stock_quantity` + ledger) but with no price-to-customer, no category, no
images: it is a backroom concept, not a catalog entry.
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
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class Item(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "items"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("1")
    )
    unit_name: Mapped[str] = mapped_column(String(32), nullable=False, default="piece")
    # Cost to the store of acquiring one `unit_quantity` of this item. Not a
    # customer-facing price — Items are never sold, so there is no `price`
    # column here the way `Product.price` exists.
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- stock. Same ledger discipline as `Product.stock_quantity` /
    # `stock_movements`, mirrored here as `item_stock_movements`.
    stock_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0"), server_default="0"
    )
    low_stock_threshold: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 3), nullable=True
    )
    track_inventory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    store: Mapped[Store] = relationship("Store", back_populates="items")

    __table_args__ = (
        CheckConstraint("unit_quantity > 0", name="ck_items_unit_quantity_positive"),
        CheckConstraint("length(currency) = 3", name="ck_items_currency_iso"),
        CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0", name="ck_items_cost_price_non_negative"
        ),
        CheckConstraint("stock_quantity >= 0", name="ck_items_stock_non_negative"),
        CheckConstraint(
            "low_stock_threshold IS NULL OR low_stock_threshold >= 0",
            name="ck_items_low_stock_non_negative",
        ),
        UniqueConstraint("store_id", "sku", name="uq_items_store_sku"),
        Index("ix_items_store_id", "store_id"),
        Index("ix_items_sku", "sku"),
        Index("ix_items_store_active", "store_id", "is_active"),
    )

    @property
    def is_available(self) -> bool:
        return self.is_active and self.deleted_at is None
