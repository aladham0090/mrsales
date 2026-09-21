"""Combo (Items/Batches/Combos round).

A Combo is a set of existing Products sold together at one combo price (the
owner's own example: burger + fries + cola). Unlike a Batch, a Combo has no
stock of its own — `ComboService` derives live availability from the minimum
`floor(component.stock_quantity / combo_item.quantity)` across its lines, and
selling one decrements each component product's stock individually (there is
deliberately no `stock_quantity` column here, structurally preventing a
combo's stock from ever drifting out of sync with its parts).

Combos, like Products, CAN carry a discount (`discounts.combo_id`); Items
never can — enforced structurally by `Item` never being a discount target.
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
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.store import Store


class Combo(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "combos"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # The combo's own sale price — independent of the sum of its components'
    # prices, since a combo is typically priced below that sum.
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Store] = relationship("Store", back_populates="combos")
    items: Mapped[list[ComboItem]] = relationship(
        "ComboItem",
        back_populates="combo",
        cascade="all, delete-orphan",
        order_by="ComboItem.created_at",
    )

    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_combos_price_non_negative"),
        CheckConstraint("length(currency) = 3", name="ck_combos_currency_iso"),
        UniqueConstraint("store_id", "name", name="uq_combos_store_name"),
        Index("ix_combos_store_id", "store_id"),
        Index("ix_combos_store_active", "store_id", "is_active"),
    )

    @property
    def is_available(self) -> bool:
        return self.is_active and self.deleted_at is None


class ComboItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One component product line of a Combo. Store ownership of the product
    is verified by `ComboService` before the row is created; RESTRICT on the
    product FK so a combo component cannot be hard-deleted out from under
    it, same discipline as `CampaignProduct` / `BatchItem`."""

    __tablename__ = "combo_items"

    combo_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("combos.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("1")
    )

    combo: Mapped[Combo] = relationship("Combo", back_populates="items")
    product: Mapped[Product] = relationship("Product")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_combo_items_quantity_positive"),
        UniqueConstraint("combo_id", "product_id", name="uq_combo_items_combo_product"),
        Index("ix_combo_items_combo_id", "combo_id"),
        Index("ix_combo_items_product_id", "product_id"),
    )
