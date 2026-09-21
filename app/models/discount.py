"""Discounts (Section 12), including the store-configured negotiation ladder.

Two hard invariants encoded here:
  * `current_uses` can never exceed `max_uses` (DB check = last line of defense);
  * ladder state is per (session, product), never a permanent product discount,
    and is unique so a concurrent double tool-call cannot double-escalate.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import DiscountType
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class Discount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "discounts"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    # NULL product_id AND NULL combo_id => store-wide discount (Section 9
    # checkout-cart rule). At most one of product_id/combo_id may be set —
    # enforced by ck_discounts_single_target below. There is deliberately no
    # item_id column: Items can never carry a discount (Items/Batches/Combos
    # round), so "discount an Item" is structurally impossible, not just
    # unsupported by the service layer.
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=True
    )
    combo_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("combos.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    discount_type: Mapped[DiscountType] = mapped_column(
        Enum(DiscountType, name="discount_type"), nullable=False
    )
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # --- Negotiation ladder (Section 12). Store-owned configuration. ---
    # Ordered list of discount values, e.g. [5, 10, 15]. NULL => not a ladder.
    # `none_as_null` matters: without it, a Python None is stored as the JSONB
    # scalar 'null' rather than SQL NULL, which fails the
    # ck_discounts_ladder_complete check for every non-ladder discount.
    steps: Mapped[list[Any] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    # Index ceiling into `steps`; the ladder can never advance past it.
    max_step: Mapped[int | None] = mapped_column(Integer, nullable=True)

    store: Mapped[Store] = relationship("Store", back_populates="discounts")

    __table_args__ = (
        CheckConstraint("discount_value >= 0", name="ck_discounts_value_non_negative"),
        CheckConstraint(
            "discount_type <> 'PERCENTAGE' OR discount_value <= 100",
            name="ck_discounts_percentage_max_100",
        ),
        CheckConstraint(
            "end_at IS NULL OR end_at > start_at", name="ck_discounts_window_valid"
        ),
        CheckConstraint("current_uses >= 0", name="ck_discounts_uses_non_negative"),
        # Final line of defense for the atomic increment (Section 12).
        CheckConstraint(
            "max_uses IS NULL OR current_uses <= max_uses",
            name="ck_discounts_uses_within_max",
        ),
        CheckConstraint("max_uses IS NULL OR max_uses > 0", name="ck_discounts_max_uses_positive"),
        CheckConstraint(
            "(steps IS NULL AND max_step IS NULL) OR (steps IS NOT NULL AND max_step IS NOT NULL)",
            name="ck_discounts_ladder_complete",
        ),
        CheckConstraint("max_step IS NULL OR max_step >= 0", name="ck_discounts_max_step_non_negative"),
        CheckConstraint(
            "product_id IS NULL OR combo_id IS NULL",
            name="ck_discounts_single_target",
        ),
        Index("ix_discounts_store_id", "store_id"),
        Index("ix_discounts_product_id", "product_id"),
        Index("ix_discounts_combo_id", "combo_id"),
        Index("ix_discounts_is_active", "is_active"),
        Index("ix_discounts_store_active_window", "store_id", "is_active", "start_at"),
    )

    @property
    def has_ladder(self) -> bool:
        return bool(self.steps) and self.max_step is not None

    @property
    def is_usage_exhausted(self) -> bool:
        return self.max_uses is not None and self.current_uses >= self.max_uses


class SessionDiscountStep(UUIDPrimaryKeyMixin, Base):
    """Per-session ladder position for one product (Section 12 / 24).

    Not a persisted product discount: it lives and dies with the chat session.
    """

    __tablename__ = "session_discount_steps"

    session_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    discount_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("discounts.id", ondelete="CASCADE"), nullable=False
    )
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Section 12: at most one escalation per product per session.
    escalation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        # Structural guarantee against double-escalation under concurrency.
        UniqueConstraint(
            "session_id", "product_id", name="uq_session_discount_steps_session_product"
        ),
        CheckConstraint("current_step >= 0", name="ck_session_step_non_negative"),
        CheckConstraint("escalation_count >= 0", name="ck_session_escalation_non_negative"),
        Index("ix_session_discount_steps_session_id", "session_id"),
    )
