"""Owner reporting tools.

Every tool here calls **the exact same service method the button-triggered
REST endpoint calls**, so an answer the assistant gives and a number on the
dashboard can never drift apart. The AI never computes a figure itself — it
only relays what the service returned, matching the codebase's stated rule
that the AI layer "may summarise this data in words but must never invent or
recompute it" (`app/schemas/report.py`).

Product and supplier arguments accept a **name or an id**: an owner speaking
naturally says "the blue mug", not a UUID. Resolution is a tenant-scoped
lookup in the owner's own store, so a name can never reach another store's row.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field

from app.ai.tools.base import ToolArgs, ToolResult
from app.ai.tools.owner_base import OwnerToolContext
from app.core.enums import StockFilter
from app.core.exceptions import ProductNotFoundException, SupplierNotFoundException
from app.repositories.product_repository import ProductRepository
from app.repositories.supplier_repository import SupplierRepository
from app.services.inventory_report_service import InventoryReportService
from app.services.report_service import ReportService
from app.services.supplier_report_service import SupplierReportService


class OwnerTool:
    """One owner-callable capability.

    Deliberately not a subclass of the customer-side `Tool`: its `run` takes
    an `OwnerToolContext`, and the type difference is what stops an owner tool
    ever being dispatched with a customer context (or vice versa).
    """

    name: str
    description: str
    args_model: type[ToolArgs]

    @classmethod
    def spec(cls):
        from app.ai.providers.base import ToolSpec

        return ToolSpec(
            name=cls.name,
            description=cls.description,
            parameters=cls.args_model.model_json_schema(),
        )

    @classmethod
    def parse_arguments(cls, raw: dict) -> ToolArgs:
        return cls.args_model.model_validate(raw)

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        raise NotImplementedError


async def _resolve_product_id(
    ctx: OwnerToolContext, raw: str
) -> uuid.UUID:
    """Accept an id or a name; resolve within the caller's own store only."""
    repository = ProductRepository(ctx.session)
    try:
        candidate = uuid.UUID(raw)
    except ValueError:
        pass
    else:
        product = await repository.get_for_store(candidate, ctx.store_id)
        if product is not None:
            return product.id
        raise ProductNotFoundException()

    matches = await repository.list_for_store(
        ctx.store_id, search=raw, limit=2, include_inactive=True
    )
    if not matches:
        raise ProductNotFoundException()
    return matches[0].id


async def _resolve_supplier_id(ctx: OwnerToolContext, raw: str) -> uuid.UUID:
    repository = SupplierRepository(ctx.session)
    try:
        candidate = uuid.UUID(raw)
    except ValueError:
        pass
    else:
        supplier = await repository.get_for_store(candidate, ctx.store_id)
        if supplier is not None:
            return supplier.id
        raise SupplierNotFoundException()

    exact = await repository.find_by_name(ctx.store_id, raw)
    if exact is not None:
        return exact.id
    matches = await repository.search_by_name(ctx.store_id, raw, limit=2)
    if not matches:
        raise SupplierNotFoundException()
    return matches[0].id


class GetSalesSummaryArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None


class GetSalesSummaryTool(OwnerTool):
    name = "get_sales_summary"
    description = (
        "Get the store's sales summary over an optional date window: order "
        "count, revenue, discounts given, distinct customers, order-status "
        "breakdown, and top products. Use for any question about sales, "
        "revenue, or how the store is performing."
    )
    args_model = GetSalesSummaryArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetSalesSummaryArgs)
        dashboard = await ReportService(ctx.session).sales_dashboard(
            ctx.auth, start=args.start, end=args.end
        )
        return ToolResult.success(
            order_count=dashboard.summary.order_count,
            revenue=str(dashboard.summary.revenue),
            discount_total=str(dashboard.summary.discount_total),
            currency=dashboard.summary.currency,
            distinct_customers=dashboard.distinct_customers,
            status_breakdown=[
                {"status": entry.status.value, "order_count": entry.order_count}
                for entry in dashboard.status_breakdown
            ],
            top_products=[
                {
                    "product_name": entry.product_name,
                    "units_sold": entry.units_sold,
                    "revenue": str(entry.revenue),
                }
                for entry in dashboard.top_products
            ],
        )


class GetProductUnitsSoldArgs(ToolArgs):
    product: str = Field(
        max_length=200, description="Product name or id, as the owner said it."
    )
    start: datetime | None = None
    end: datetime | None = None


class GetProductUnitsSoldTool(OwnerTool):
    name = "get_product_units_sold"
    description = (
        "Get how many units of one product the store has sold, over an "
        "optional date window, plus its revenue and current stock. Use for "
        "questions like 'how many units of X have we sold'."
    )
    args_model = GetProductUnitsSoldArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetProductUnitsSoldArgs)
        try:
            product_id = await _resolve_product_id(ctx, args.product)
        except ProductNotFoundException:
            return ToolResult.failure(
                f"No product matching '{args.product}' was found in this store."
            )
        result = await InventoryReportService(ctx.session).units_sold_for_product(
            ctx.auth, product_id, start=args.start, end=args.end
        )
        return ToolResult.success(
            product_name=result.product_name,
            units_sold=result.units_sold,
            revenue=str(result.revenue),
            order_count=result.order_count,
            stock_quantity=str(result.stock_quantity),
        )


class GetInventoryStatusArgs(ToolArgs):
    product: str | None = Field(
        default=None,
        max_length=200,
        description="Optional product name or id. Omit for a store-wide summary.",
    )


class GetInventoryStatusTool(OwnerTool):
    name = "get_inventory_status"
    description = (
        "Get current stock levels: either a store-wide summary (units in "
        "stock, stock value, and what is out of stock, low, or due for "
        "reorder) or one product's stock if a product is named."
    )
    args_model = GetInventoryStatusArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetInventoryStatusArgs)
        service = InventoryReportService(ctx.session)

        if args.product is not None:
            try:
                product_id = await _resolve_product_id(ctx, args.product)
            except ProductNotFoundException:
                return ToolResult.failure(
                    f"No product matching '{args.product}' was found in this store."
                )
            result = await service.units_sold_for_product(ctx.auth, product_id)
            return ToolResult.success(
                product_name=result.product_name,
                stock_quantity=str(result.stock_quantity),
                units_sold=result.units_sold,
            )

        dashboard = await service.dashboard(ctx.auth)
        return ToolResult.success(
            tracked_products=dashboard.summary.tracked_products,
            total_units=str(dashboard.summary.total_units),
            stock_value=str(dashboard.summary.stock_value),
            currency=dashboard.summary.currency,
            out_of_stock_count=dashboard.summary.out_of_stock_count,
            low_stock_count=dashboard.summary.low_stock_count,
            reorder_count=dashboard.summary.reorder_count,
            needs_attention=[
                {
                    "product_name": entry.product_name,
                    "stock_quantity": str(entry.stock_quantity),
                    "is_out_of_stock": entry.is_out_of_stock,
                    "needs_reorder": entry.needs_reorder,
                }
                for entry in dashboard.attention_products
            ],
        )


class GetStockListArgs(ToolArgs):
    stock_filter: StockFilter = Field(
        description=(
            "Which product list to fetch: IN_STOCK, LOW_STOCK, or "
            "OUT_OF_STOCK."
        )
    )


class GetStockListTool(OwnerTool):
    name = "get_stock_list"
    description = (
        "Get the actual product list behind one stock status — every "
        "product that is in stock, low on stock, or out of stock. Use this "
        "when the owner wants to see WHICH products, not just a count "
        "(for that, use get_inventory_status instead)."
    )
    args_model = GetStockListArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetStockListArgs)
        result = await InventoryReportService(ctx.session).stock_by_filter(
            ctx.auth, args.stock_filter, limit=200
        )
        return ToolResult.success(
            stock_filter=args.stock_filter.value,
            total=result.total,
            products=[
                {
                    "product_name": entry.product_name,
                    "sku": entry.sku,
                    "stock_quantity": str(entry.stock_quantity),
                }
                for entry in result.items
            ],
        )


class GetSupplierSpendArgs(ToolArgs):
    supplier: str | None = Field(
        default=None,
        max_length=200,
        description="Optional supplier name or id. Omit for all suppliers.",
    )
    start: datetime | None = None
    end: datetime | None = None


class GetSupplierSpendTool(OwnerTool):
    name = "get_supplier_spend"
    description = (
        "Get what the store has spent with its suppliers and what it still "
        "owes, including which purchase orders are outstanding or overdue. "
        "Use for questions about suppliers, purchasing, or money owed."
    )
    args_model = GetSupplierSpendArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetSupplierSpendArgs)
        supplier_id: uuid.UUID | None = None
        if args.supplier is not None:
            try:
                supplier_id = await _resolve_supplier_id(ctx, args.supplier)
            except SupplierNotFoundException:
                return ToolResult.failure(
                    f"No supplier matching '{args.supplier}' was found in this store."
                )

        summary = await SupplierReportService(ctx.session).spend_summary(
            ctx.auth, supplier_id=supplier_id, start=args.start, end=args.end
        )
        return ToolResult.success(
            purchase_order_count=summary.purchase_order_count,
            total_cost=str(summary.total_cost),
            amount_paid=str(summary.amount_paid),
            remaining_amount=str(summary.remaining_amount),
            currency=summary.currency,
            by_supplier=[
                {
                    "supplier_name": entry.supplier_name,
                    "purchase_order_count": entry.purchase_order_count,
                    "total_cost": str(entry.total_cost),
                    "remaining_amount": str(entry.remaining_amount),
                }
                for entry in summary.by_supplier
            ],
            outstanding=[
                {
                    "po_number": entry.po_number,
                    "supplier_name": entry.supplier_name,
                    "remaining_amount": str(entry.remaining_amount),
                    "due_date": entry.due_date.isoformat() if entry.due_date else None,
                    "is_overdue": entry.is_overdue,
                }
                for entry in summary.outstanding
            ],
        )


class GetStockMovementHistoryArgs(ToolArgs):
    product: str = Field(
        max_length=200, description="Product name or id, as the owner said it."
    )
    start: datetime | None = None
    end: datetime | None = None


class GetStockMovementHistoryTool(OwnerTool):
    name = "get_stock_movement_history"
    description = (
        "Get the stock movement ledger for one product: how much came in "
        "from purchases, went out as sales, was restocked, or was manually "
        "adjusted. Use to explain why a product's stock is at its current level."
    )
    args_model = GetStockMovementHistoryArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetStockMovementHistoryArgs)
        try:
            product_id = await _resolve_product_id(ctx, args.product)
        except ProductNotFoundException:
            return ToolResult.failure(
                f"No product matching '{args.product}' was found in this store."
            )
        history = await InventoryReportService(ctx.session).movement_history(
            ctx.auth, product_id, start=args.start, end=args.end, limit=20
        )
        return ToolResult.success(
            product_name=history.product_name,
            current_quantity=str(history.current_quantity),
            totals_by_reason=[
                {
                    "reason": entry.reason.value,
                    "net_quantity": str(entry.net_quantity),
                    "movement_count": entry.movement_count,
                }
                for entry in history.totals_by_reason
            ],
            movements=[
                {
                    "quantity_delta": str(m.quantity_delta),
                    "reason": m.reason.value,
                    "resulting_quantity": str(m.resulting_quantity),
                    "created_at": m.created_at.isoformat(),
                }
                for m in history.movements
            ],
        )
