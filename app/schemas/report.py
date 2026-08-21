"""Reporting API contracts — Section 50.

Every figure here is a deterministic SQL aggregate; the AI layer may
summarise this data in words but must never invent or recompute it
(ARCHITECTURE.md section 13, retrieval note).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import OrderStatus


class ReportWindowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: datetime | None = None
    end: datetime | None = None


class SalesSummaryResponse(BaseModel):
    order_count: int
    subtotal: Decimal
    discount_total: Decimal
    delivery_fee: Decimal
    revenue: Decimal


class StatusBreakdownEntry(BaseModel):
    status: OrderStatus
    order_count: int


class TopProductEntry(BaseModel):
    product_id: uuid.UUID
    product_name: str
    units_sold: int
    revenue: Decimal


class SalesDashboardResponse(BaseModel):
    """One call, everything a store owner's dashboard needs (Section 50)."""

    summary: SalesSummaryResponse
    status_breakdown: list[StatusBreakdownEntry]
    top_products: list[TopProductEntry]
    distinct_customers: int
