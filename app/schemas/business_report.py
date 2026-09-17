"""SQL reporting round — response contracts for the reports built to match
`Reporting/MrSales_Reports_Blueprint.html`.

Every figure is a deterministic SQL aggregate; the AI layer may summarise
this data in words but must never invent or recompute it — the same rule
`app/schemas/report.py` and `app/schemas/inventory_report.py` state.

Every list-shaped response carries `total`/`limit`/`offset`/`truncated` so a
caller — human or AI — always knows whether it is looking at the whole
answer or needs the export endpoint for the rest.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import ExpenseStatus, PaymentMethod, StockMovementReason


class Paged(BaseModel):
    """Mixin-by-composition: every SQL-round list response repeats these
    four fields so the row-limit/download contract stays identical across
    all 13 reports (Enhance-round precedent: `ProductStockListResponse`)."""

    total: int
    limit: int
    offset: int
    truncated: bool


# --- #1 Executive Overview --------------------------------------------------


class ExecutiveOverviewResponse(BaseModel):
    currency: str
    online_order_count: int
    online_revenue: Decimal
    pos_order_count: int
    pos_revenue: Decimal
    total_revenue: Decimal
    units_sold: int
    stock_value: Decimal
    stock_value_basis: str = "current supplier cost, not historical"
    outstanding_payables: Decimal


# --- #6 Products (extends inventory_report.py's stock entries) -------------


class ProductPerformanceEntry(BaseModel):
    product_id: uuid.UUID
    product_name: str
    sku: str | None
    units_sold: int
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    margin_basis: str = (
        "cost only counted for sales made after this round shipped; "
        "older sales have no cost snapshot and are excluded from cogs/margin"
    )


class ProductPerformanceResponse(Paged):
    currency: str
    items: list[ProductPerformanceEntry]


class SlowMoverEntry(BaseModel):
    product_id: uuid.UUID
    product_name: str
    stock_quantity: Decimal
    last_sale_at: datetime | None
    idle_days_threshold: int


class SlowMoversResponse(Paged):
    items: list[SlowMoverEntry]


class PriceChangeEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    old_price: Decimal
    new_price: Decimal
    changed_at: datetime


class ProductPriceHistoryResponse(BaseModel):
    product_id: uuid.UUID
    product_name: str
    changes: list[PriceChangeEntry]


# --- #5 Inventory extensions -------------------------------------------------


class StockLedgerEntry(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    quantity_delta: Decimal
    reason: StockMovementReason
    resulting_quantity: Decimal
    created_at: datetime


class StockLedgerResponse(Paged):
    items: list[StockLedgerEntry]


class StockAgingEntry(BaseModel):
    product_id: uuid.UUID
    product_name: str
    stock_quantity: Decimal
    last_inbound_at: datetime | None
    days_since_inbound: int | None


class StockAgingResponse(Paged):
    items: list[StockAgingEntry]


class ReplenishmentSuggestion(BaseModel):
    product_id: uuid.UUID
    product_name: str
    current_stock: Decimal
    incoming: Decimal
    average_daily_demand: Decimal
    forecast_horizon_days: int
    projected_stock: Decimal
    suggested_reorder_qty: Decimal


class ForecastResponse(BaseModel):
    lookback_days: int
    forecast_horizon_days: int
    formula: str = (
        "projected_stock = current_stock + incoming "
        "- (average_daily_demand * forecast_horizon_days); "
        "flagged when projected_stock < 0"
    )
    at_risk: list[ReplenishmentSuggestion]


# --- #4 Supplier extensions ---------------------------------------------------


class CostMovementPoint(BaseModel):
    purchase_order_created_at: datetime
    po_number: str
    supplier_id: uuid.UUID
    supplier_name: str
    unit_cost: Decimal


class SupplierCostMovementResponse(BaseModel):
    product_id: uuid.UUID
    points: list[CostMovementPoint]


class OnTimeDeliveryResponse(BaseModel):
    received_with_expectation: int
    on_time_count: int
    on_time_rate: Decimal | None


class AgingBucket(BaseModel):
    label: str
    amount: Decimal


class OutstandingAgingResponse(BaseModel):
    currency: str
    as_of: date
    buckets: list[AgingBucket]


# --- #7 Customers -------------------------------------------------------------


class CustomerSummaryEntry(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    order_count: int
    revenue: Decimal
    last_order_at: datetime | None


class CustomersReportResponse(BaseModel):
    currency: str
    customer_count: int
    returning_customer_count: int
    new_customer_count: int
    repeat_purchase_rate: Decimal
    order_count: int
    revenue: Decimal
    average_order_value: Decimal
    top_customers: list[CustomerSummaryEntry]
    receivables_note: str = (
        "not tracked - Mr.Sales has no customer credit/AR concept; "
        "every order is paid in full"
    )


# --- #8 Expenses ---------------------------------------------------------------


class ExpenseCreateRequest(BaseModel):
    category: str
    description: str | None = None
    amount: Decimal
    currency: str = "EGP"
    expense_date: date
    is_recurring: bool = False
    status: ExpenseStatus = ExpenseStatus.APPROVED


class ExpenseUpdateRequest(BaseModel):
    category: str | None = None
    description: str | None = None
    amount: Decimal | None = None
    expense_date: date | None = None
    is_recurring: bool | None = None
    status: ExpenseStatus | None = None


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    category: str
    description: str | None
    amount: Decimal
    currency: str
    expense_date: date
    is_recurring: bool
    status: ExpenseStatus
    created_at: datetime


class ExpenseCategoryTotal(BaseModel):
    category: str
    total_amount: Decimal
    expense_count: int


class ExpensesReportResponse(Paged):
    currency: str
    total_amount: Decimal
    expense_count: int
    by_category: list[ExpenseCategoryTotal]
    items: list[ExpenseResponse]


# --- #9 Profit & Loss -----------------------------------------------------------


class ProfitAndLossResponse(BaseModel):
    currency: str
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    gross_margin: Decimal | None
    expenses_total: Decimal
    net_profit: Decimal
    lines_missing_cost: int
    total_lines: int
    cogs_note: str = (
        "cogs excludes sale lines with no cost snapshot on file "
        "(sales made before this feature shipped, or products with no "
        "supplier cost); see lines_missing_cost / total_lines"
    )


# --- #10 Payments ----------------------------------------------------------------


class PosCollectionEntry(BaseModel):
    payment_method: PaymentMethod
    order_count: int
    amount: Decimal


class PaymentsReportResponse(BaseModel):
    currency: str
    payables_amount_paid: Decimal
    payables_payment_count: int
    outstanding_payables: Decimal
    pos_collections_by_method: list[PosCollectionEntry]
    receivables_note: str = (
        "not tracked - no customer credit in this business model"
    )


# --- #11 Staff -----------------------------------------------------------------


class StaffSalesEntry(BaseModel):
    user_id: uuid.UUID
    email: str
    order_count: int
    sales_total: Decimal
    commission_amount: Decimal | None = None


class StaffReportResponse(BaseModel):
    currency: str
    entries: list[StaffSalesEntry]
    attribution_note: str = (
        "pos-attributed sales only - customer-facing online orders have no "
        "cashier/employee linkage in this schema"
    )


# --- #12 Campaigns -----------------------------------------------------------------


class CampaignPerformanceCreateRequest(BaseModel):
    reported_on: date
    amount_spent: Decimal
    leads: int = 0
    conversions: int = 0
    attributed_revenue: Decimal = Decimal("0.00")


class CampaignPerformanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    campaign_id: uuid.UUID
    reported_on: date
    amount_spent: Decimal
    leads: int
    conversions: int
    attributed_revenue: Decimal
    roas: Decimal | None


class CampaignPerformanceListResponse(BaseModel):
    campaign_id: uuid.UUID
    currency: str
    total_spent: Decimal
    total_attributed_revenue: Decimal
    overall_roas: Decimal | None
    entries: list[CampaignPerformanceResponse]
    data_source_note: str = (
        "manually reported by the store owner - no ad-platform integration "
        "exists, these figures are only as accurate as what was entered"
    )


# --- #13 AI Business Insights -----------------------------------------------------


class BusinessInsight(BaseModel):
    kind: str
    title: str
    detail: str
    evidence: dict
    date_range_note: str


class BusinessInsightsResponse(BaseModel):
    generated_at: datetime
    insights: list[BusinessInsight]
