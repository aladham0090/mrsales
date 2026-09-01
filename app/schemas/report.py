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
    currency: str


class StatusBreakdownEntry(BaseModel):
    status: OrderStatus
    order_count: int


class TopProductEntry(BaseModel):
    product_id: uuid.UUID
    product_name: str
    units_sold: int
    revenue: Decimal


class PosSalesSummary(BaseModel):
    """In-store point-of-sale totals for the same window (V1.0.0.5).

    A separate block from `summary` (customer online orders) so a store owner
    sees both channels without either number contaminating the other.
    `revenue` counts COMPLETED POS orders only; `voided_count` /
    `voided_total` are the reversed sales in the window. `cash_pool_balance`
    is the all-time SUM of the store cash-movement ledger (a running balance,
    not a period figure).
    """

    order_count: int
    revenue: Decimal
    voided_count: int
    voided_total: Decimal
    cash_pool_balance: Decimal
    currency: str


class SalesDashboardResponse(BaseModel):
    """One call, everything a store owner's dashboard needs (Section 50)."""

    summary: SalesSummaryResponse
    status_breakdown: list[StatusBreakdownEntry]
    top_products: list[TopProductEntry]
    distinct_customers: int
    #: In-store POS sales for the same window (V1.0.0.5).
    pos: PosSalesSummary


class RevenuePoint(BaseModel):
    """One calendar day (UTC). Days with no qualifying orders are included
    with zeroes so a chart never has to guess at gaps."""

    date: str
    order_count: int
    revenue: Decimal


class RevenueTimeseriesResponse(BaseModel):
    points: list[RevenuePoint]
