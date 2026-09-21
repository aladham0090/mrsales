"""Order payment verification API contracts (payment-photo-verification
round). Upload is a multipart file, same shape as the product photo upload
route — no JSON body schema needed for the request."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import PaymentVerificationStatus


class OrderPaymentVerificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    status: PaymentVerificationStatus
    extracted_payment_id: str | None
    extracted_amount: Decimal | None
    extracted_date: date | None
    ai_edited_suspected: bool | None
    # Customer-facing only on a FAILED verdict; None while PENDING or PASSED.
    reasoning: str | None
    created_at: datetime
    resolved_at: datetime | None
