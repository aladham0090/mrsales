"""Store delivery settings (Section 13). Fees are computed server-side only."""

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
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class StoreDeliverySettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "store_delivery_settings"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    # Threshold at/above which delivery is free (see ARCHITECTURE.md section 7).
    minimum_order_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    estimated_delivery_minutes: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    service_area: Mapped[str | None] = mapped_column(Text, nullable=True)

    store: Mapped[Store] = relationship("Store", back_populates="delivery_settings")

    __table_args__ = (
        CheckConstraint("delivery_fee >= 0", name="ck_delivery_fee_non_negative"),
        CheckConstraint(
            "minimum_order_amount IS NULL OR minimum_order_amount >= 0",
            name="ck_delivery_minimum_non_negative",
        ),
        CheckConstraint(
            "estimated_delivery_minutes IS NULL OR estimated_delivery_minutes > 0",
            name="ck_delivery_eta_positive",
        ),
        Index("ix_store_delivery_settings_store_id", "store_id"),
    )
