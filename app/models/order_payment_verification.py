"""OrderPaymentVerification (payment-photo-verification round).

One row per photo a customer submits as proof of a WALLET_INSTAPAY/
WALLET_VODAFONE payment for an order. An order may accumulate more than one
row if an earlier attempt failed and the customer retried with a new photo —
this is an append-only attempt log, not a single mutable field on `Order`,
so a failed attempt's reasoning is never lost.

`Order.payment_verified_at` (set only on a PASSED verification) is what the
rest of the app actually checks; this table is the evidence trail behind
that decision.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import PaymentVerificationStatus
from app.database.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.order import Order


class OrderPaymentVerification(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "order_payment_verifications"

    order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Relative path under the same self-hosted disk storage convention as
    # ProductImage.storage_url — never a raw filesystem path.
    photo_storage_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    status: Mapped[PaymentVerificationStatus] = mapped_column(
        Enum(PaymentVerificationStatus, name="payment_verification_status"),
        nullable=False,
        default=PaymentVerificationStatus.PENDING,
    )

    # --- what the OCR/LLM extraction found on the photo ---------------------
    extracted_payment_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    extracted_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    extracted_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    ai_edited_suspected: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # The model's own explanation, shown back to the customer on a failure
    # ("amount does not match", "date is missing", "image looks AI-edited").
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Raw OCR text, kept for support/debugging — never shown to the customer.
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    order: Mapped[Order] = relationship("Order")

    __table_args__ = (
        CheckConstraint(
            "extracted_amount IS NULL OR extracted_amount >= 0",
            name="ck_order_payment_verifications_amount_non_negative",
        ),
        Index("ix_order_payment_verifications_order_id", "order_id"),
        Index("ix_order_payment_verifications_status", "status"),
    )
