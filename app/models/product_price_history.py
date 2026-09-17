"""Product price history (SQL reporting round).

`Product.price` has always been a live, mutable field with zero history: a
price change was silently lossy before this. Every future price change is
recorded here (see `ProductService.update`), so the Products report can show
a real price-change count/timeline instead of nothing. Rows are never written
retroactively — history starts from whenever this table was introduced.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product


class ProductPriceHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "product_price_history"

    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    old_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    product: Mapped[Product] = relationship("Product")

    __table_args__ = (
        CheckConstraint("old_price >= 0", name="ck_product_price_history_old_non_negative"),
        CheckConstraint("new_price >= 0", name="ck_product_price_history_new_non_negative"),
        Index("ix_product_price_history_product_id", "product_id"),
        Index("ix_product_price_history_changed_at", "changed_at"),
    )
