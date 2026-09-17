"""Inventory and supplier reporting contracts.

Every figure here is a deterministic SQL aggregate; the AI layer may summarise
this data in words but must never invent or recompute it — the same rule
`app/schemas/report.py` states for sales reporting, extended to inventory and
purchasing.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.core.enums import (
    PurchaseOrderPaymentStatus,
    PurchaseOrderStatus,
    StockMovementReason,
)


class InventorySummaryResponse(BaseModel):
    tracked_products: int
    total_units: Decimal
    out_of_stock_count: int
    low_stock_count: int
    reorder_count: int
    stock_value: Decimal
    currency: str


class ProductStockEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: uuid.UUID
    product_name: str
    sku: str | None
    stock_quantity: Decimal
    low_stock_threshold: Decimal | None
    reorder_point: Decimal | None
    track_inventory: bool
    is_out_of_stock: bool
    is_low_stock: bool
    needs_reorder: bool


class InventoryDashboardResponse(BaseModel):
    """One call, everything a store owner's inventory dashboard needs."""

    summary: InventorySummaryResponse
    attention_products: list[ProductStockEntry]


class ProductStockListResponse(BaseModel):
    """The report behind tapping a dashboard tile: every product matching one
    stock filter (in stock / low stock / out of stock), paged."""

    items: list[ProductStockEntry]
    total: int
    limit: int
    offset: int


class ProductUnitsSoldResponse(BaseModel):
    """Answers "how many units of X have we sold" for both the button and the
    AI path, from the same aggregate."""

    product_id: uuid.UUID
    product_name: str
    units_sold: int
    revenue: Decimal
    order_count: int
    stock_quantity: Decimal


class StockMovementEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    quantity_delta: Decimal
    reason: StockMovementReason
    reference_type: str | None
    reference_id: uuid.UUID | None
    resulting_quantity: Decimal
    created_at: datetime


class MovementTotalEntry(BaseModel):
    reason: StockMovementReason
    net_quantity: Decimal
    movement_count: int


class StockMovementHistoryResponse(BaseModel):
    product_id: uuid.UUID
    product_name: str
    current_quantity: Decimal
    totals_by_reason: list[MovementTotalEntry]
    movements: list[StockMovementEntry]


class SupplierSpendEntry(BaseModel):
    supplier_id: uuid.UUID
    supplier_name: str
    purchase_order_count: int
    total_cost: Decimal
    amount_paid: Decimal
    remaining_amount: Decimal


class OutstandingPurchaseOrderEntry(BaseModel):
    purchase_order_id: uuid.UUID
    po_number: str
    supplier_id: uuid.UUID
    supplier_name: str
    total_cost: Decimal
    amount_paid: Decimal
    remaining_amount: Decimal
    due_date: date | None
    payment_status: PurchaseOrderPaymentStatus
    is_overdue: bool


class SupplierSpendResponse(BaseModel):
    """Spend by supplier plus what is still owed and to whom."""

    purchase_order_count: int
    total_cost: Decimal
    amount_paid: Decimal
    remaining_amount: Decimal
    currency: str
    by_supplier: list[SupplierSpendEntry]
    outstanding: list[OutstandingPurchaseOrderEntry]


class PurchaseOrderExportRow(BaseModel):
    """Documented for the CSV route; the export itself writes plain text."""

    po_number: str
    status: PurchaseOrderStatus
    supplier_name: str
    product_name: str
