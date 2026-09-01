"""Employee POS shift API contracts (V1.0.0.5).

The client sends nothing to open a shift (the caller identity is the shift
owner) and only the shift id to close it. The report figures are all
server-computed from `pos_orders`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import PaymentMethod, PosOrderStatus, ShiftStatus


class PosShiftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    employee_user_id: uuid.UUID | None
    status: ShiftStatus
    started_at: datetime
    ended_at: datetime | None
    orders_total: int
    orders_completed: int
    orders_voided: int
    gross_sales: Decimal
    net_sales: Decimal
    currency: str
    created_at: datetime


class PosShiftOrderLine(BaseModel):
    """One POS order rung during the shift, for the detailed report."""

    id: uuid.UUID
    receipt_number: int | None
    status: PosOrderStatus
    payment_method: PaymentMethod
    total: Decimal
    created_at: datetime


class PosShiftReportResponse(BaseModel):
    """A single shift's full report: the shift row plus its POS orders.

    For a RUNNING shift the counts are computed live; for an ENDED shift they
    are the frozen snapshot. `employee_name` is resolved from the user record.
    """

    shift: PosShiftResponse
    employee_name: str | None
    orders: list[PosShiftOrderLine]
