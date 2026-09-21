"""Batch (Items/Batches/Combos round).

A Batch is a recipe: a fixed list of Item quantities (`BatchItem` lines) that,
when produced, are consumed from item stock and credit `output_quantity`
units of stock onto one target `Product` (the owner's own example: a "pizza
batch" recipe of tomato + vinegar + mushrooms + ... produces 2 pizzas).

Producing a batch is a single atomic operation recorded as a `BatchProduction`
row — the ledger entry that ties together the item consumption
(`item_stock_movements`) and the product credit (`stock_movements`) for one
production run, the same self-auditing discipline as `StockMovement` itself.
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
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.item import Item
    from app.models.product import Product
    from app.models.store import Store


class Batch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "batches"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # The product this recipe restocks when produced. RESTRICT: a product
    # backing a live recipe cannot be hard-deleted out from under it (same
    # guard as `CampaignProduct.product_id`).
    output_product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # How many output_product units one production run yields (the owner's
    # "makes a pizza batch, then this batch can produce 2 pizza").
    output_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Store] = relationship("Store", back_populates="batches")
    output_product: Mapped[Product] = relationship("Product")
    recipe_lines: Mapped[list[BatchItem]] = relationship(
        "BatchItem",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchItem.created_at",
    )

    __table_args__ = (
        CheckConstraint(
            "output_quantity > 0", name="ck_batches_output_quantity_positive"
        ),
        UniqueConstraint("store_id", "name", name="uq_batches_store_name"),
        Index("ix_batches_store_id", "store_id"),
        Index("ix_batches_output_product_id", "output_product_id"),
        Index("ix_batches_store_active", "store_id", "is_active"),
    )


class BatchItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One recipe line: how much of one Item a single production run of a
    Batch consumes. Store ownership of the item is verified by
    `BatchService` before the row is created, same discipline as
    `CampaignProduct`."""

    __tablename__ = "batch_items"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    # RESTRICT: an item consumed by a live recipe cannot be hard-deleted.
    item_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_required: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)

    batch: Mapped[Batch] = relationship("Batch", back_populates="recipe_lines")
    item: Mapped[Item] = relationship("Item")

    __table_args__ = (
        CheckConstraint(
            "quantity_required > 0", name="ck_batch_items_quantity_positive"
        ),
        UniqueConstraint("batch_id", "item_id", name="uq_batch_items_batch_item"),
        Index("ix_batch_items_batch_id", "batch_id"),
        Index("ix_batch_items_item_id", "item_id"),
    )


class BatchProduction(UUIDPrimaryKeyMixin, Base):
    """One production run of a Batch: how many runs, a snapshot of the recipe
    consumed (in case the recipe changes later), and the resulting product
    stock credited. Append-only, same as `StockMovement` — this is the
    audit trail answering "why did item/product stock change."
    """

    __tablename__ = "batch_productions"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    runs: Mapped[int] = mapped_column(nullable=False, default=1)
    # output_quantity * runs, snapshotted so a later recipe edit never
    # rewrites production history.
    output_quantity_produced: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("runs > 0", name="ck_batch_productions_runs_positive"),
        CheckConstraint(
            "output_quantity_produced > 0",
            name="ck_batch_productions_output_positive",
        ),
        Index("ix_batch_productions_store_id", "store_id"),
        Index("ix_batch_productions_batch_id", "batch_id"),
        Index("ix_batch_productions_store_created", "store_id", "created_at"),
    )
