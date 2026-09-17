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
from app.services.business_report_service import BusinessReportService
from app.services.expense_service import ExpenseService
from app.services.inventory_report_service import InventoryReportService
from app.services.report_service import ReportService
from app.services.supplier_report_service import SupplierReportService

# The row-limit/download contract every SQL-round report tool shares
# (Enhance.txt item 6, extended to the SQL reporting round): the AI never
# receives more than this many rows inline — beyond that, the owner is told
# to use the matching download endpoint rather than the tool silently
# truncating with no indication.
_AI_ROW_LIMIT = 25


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


# --- SQL reporting round: one tool per blueprint report ---------------------


class DateRangeArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None


class GetExecutiveOverviewTool(OwnerTool):
    name = "get_executive_overview"
    description = (
        "Get a one-screen business overview: combined online + in-store "
        "revenue, units sold, current stock value, and what is still owed "
        "to suppliers. Use for broad 'how is the business doing' questions."
    )
    args_model = DateRangeArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, DateRangeArgs)
        result = await BusinessReportService(ctx.session).overview(
            ctx.auth, start=args.start, end=args.end
        )
        return ToolResult.success(
            currency=result.currency,
            online_revenue=str(result.online_revenue),
            pos_revenue=str(result.pos_revenue),
            total_revenue=str(result.total_revenue),
            units_sold=result.units_sold,
            stock_value=str(result.stock_value),
            stock_value_basis=result.stock_value_basis,
            outstanding_payables=str(result.outstanding_payables),
        )


class GetProductPerformanceArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None


class GetProductPerformanceTool(OwnerTool):
    name = "get_product_performance"
    description = (
        "Get units sold, revenue, and gross profit per product, ranked by "
        "revenue. Use for 'which products make the most money / profit' "
        "questions. Only the top rows are returned inline; say so if the "
        "owner needs the full list."
    )
    args_model = GetProductPerformanceArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetProductPerformanceArgs)
        result = await InventoryReportService(ctx.session).product_performance(
            ctx.auth, start=args.start, end=args.end, limit=_AI_ROW_LIMIT
        )
        return ToolResult.success(
            currency=result.currency,
            truncated=result.truncated,
            items=[
                {
                    "product_name": e.product_name,
                    "units_sold": e.units_sold,
                    "revenue": str(e.revenue),
                    "gross_profit": str(e.gross_profit),
                }
                for e in result.items
            ],
            margin_note=(
                result.items[0].margin_basis if result.items else None
            ),
        )


class GetSlowMoversArgs(ToolArgs):
    idle_days: int = Field(
        default=30, ge=1, le=365, description="Days with no sale to count as slow-moving."
    )


class GetSlowMoversTool(OwnerTool):
    name = "get_slow_movers"
    description = (
        "Get active products that have not sold in the given number of "
        "days (default 30) — slow movers / dead stock. Use for 'what isn't "
        "selling' questions."
    )
    args_model = GetSlowMoversArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetSlowMoversArgs)
        result = await InventoryReportService(ctx.session).slow_movers(
            ctx.auth, idle_days=args.idle_days, limit=_AI_ROW_LIMIT
        )
        return ToolResult.success(
            truncated=result.truncated,
            items=[
                {
                    "product_name": e.product_name,
                    "stock_quantity": str(e.stock_quantity),
                    "last_sale_at": e.last_sale_at.isoformat()
                    if e.last_sale_at
                    else None,
                }
                for e in result.items
            ],
        )


class GetInventoryForecastArgs(ToolArgs):
    lookback_days: int = Field(default=30, ge=1, le=365)
    forecast_horizon_days: int = Field(default=14, ge=1, le=90)


class GetInventoryForecastTool(OwnerTool):
    name = "get_inventory_forecast"
    description = (
        "Get products projected to run out of stock, based on recent sales "
        "rate and confirmed incoming purchase orders. Use for 'what am I "
        "going to run out of' or reorder-planning questions."
    )
    args_model = GetInventoryForecastArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetInventoryForecastArgs)
        result = await InventoryReportService(ctx.session).forecast(
            ctx.auth,
            lookback_days=args.lookback_days,
            forecast_horizon_days=args.forecast_horizon_days,
        )
        return ToolResult.success(
            lookback_days=result.lookback_days,
            forecast_horizon_days=result.forecast_horizon_days,
            at_risk=[
                {
                    "product_name": e.product_name,
                    "current_stock": str(e.current_stock),
                    "incoming": str(e.incoming),
                    "projected_stock": str(e.projected_stock),
                    "suggested_reorder_qty": str(e.suggested_reorder_qty),
                }
                for e in result.at_risk[:_AI_ROW_LIMIT]
            ],
        )


class GetCustomersReportArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None


class GetCustomersReportTool(OwnerTool):
    name = "get_customers_report"
    description = (
        "Get customer behaviour: order count, revenue, repeat-purchase "
        "rate, new vs returning customers, and the top customers by "
        "revenue. Use for questions about customers or repeat buyers. "
        "Mr.Sales has no customer credit — there is no outstanding-balance "
        "figure to report."
    )
    args_model = GetCustomersReportArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetCustomersReportArgs)
        result = await BusinessReportService(ctx.session).customers_report(
            ctx.auth, start=args.start, end=args.end, limit=_AI_ROW_LIMIT
        )
        return ToolResult.success(
            currency=result.currency,
            customer_count=result.customer_count,
            returning_customer_count=result.returning_customer_count,
            repeat_purchase_rate=str(result.repeat_purchase_rate),
            average_order_value=str(result.average_order_value),
            top_customers=[
                {
                    "customer_name": c.customer_name,
                    "order_count": c.order_count,
                    "revenue": str(c.revenue),
                }
                for c in result.top_customers
            ],
        )


class GetExpensesReportArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None
    category: str | None = None


class GetExpensesReportTool(OwnerTool):
    name = "get_expenses_report"
    description = (
        "Get business expenses: total spend, breakdown by category, and "
        "the underlying entries. Use for questions about costs or "
        "spending. Requires the owner-level finance permission."
    )
    args_model = GetExpensesReportArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetExpensesReportArgs)
        start_date = args.start.date() if args.start else None
        end_date = args.end.date() if args.end else None
        result = await ExpenseService(ctx.session).report(
            ctx.auth,
            start=start_date,
            end=end_date,
            category=args.category,
            limit=_AI_ROW_LIMIT,
        )
        return ToolResult.success(
            currency=result.currency,
            total_amount=str(result.total_amount),
            truncated=result.truncated,
            by_category=[
                {
                    "category": c.category,
                    "total_amount": str(c.total_amount),
                    "expense_count": c.expense_count,
                }
                for c in result.by_category
            ],
        )


class GetProfitAndLossTool(OwnerTool):
    name = "get_profit_and_loss"
    description = (
        "Get Profit & Loss for a date window: revenue, cost of goods sold, "
        "gross profit, expenses, and net profit. Use for 'how much profit "
        "did we make' questions. COGS only counts sales made after cost "
        "tracking existed — say so if lines_missing_cost is non-zero."
    )
    args_model = DateRangeArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, DateRangeArgs)
        result = await BusinessReportService(ctx.session).profit_and_loss(
            ctx.auth, start=args.start, end=args.end
        )
        return ToolResult.success(
            currency=result.currency,
            revenue=str(result.revenue),
            cogs=str(result.cogs),
            gross_profit=str(result.gross_profit),
            gross_margin=str(result.gross_margin) if result.gross_margin else None,
            expenses_total=str(result.expenses_total),
            net_profit=str(result.net_profit),
            lines_missing_cost=result.lines_missing_cost,
            total_lines=result.total_lines,
        )


class GetPaymentsReportTool(OwnerTool):
    name = "get_payments_report"
    description = (
        "Get money paid to suppliers, what is still outstanding, and how "
        "customers paid at the till (cash/card/wallet breakdown). "
        "Mr.Sales has no customer credit, so there is no receivables figure."
    )
    args_model = DateRangeArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, DateRangeArgs)
        result = await BusinessReportService(ctx.session).payments_report(
            ctx.auth, start=args.start, end=args.end
        )
        return ToolResult.success(
            currency=result.currency,
            payables_amount_paid=str(result.payables_amount_paid),
            outstanding_payables=str(result.outstanding_payables),
            pos_collections_by_method=[
                {
                    "payment_method": c.payment_method.value,
                    "order_count": c.order_count,
                    "amount": str(c.amount),
                }
                for c in result.pos_collections_by_method
            ],
        )


class GetStaffReportTool(OwnerTool):
    name = "get_staff_report"
    description = (
        "Get POS sales attributed to each employee: how many orders they "
        "rang up and the total sales value. Use for 'who is selling the "
        "most' questions. Only covers in-store POS sales — online orders "
        "have no employee attribution."
    )
    args_model = DateRangeArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, DateRangeArgs)
        result = await BusinessReportService(ctx.session).staff_report(
            ctx.auth, start=args.start, end=args.end
        )
        return ToolResult.success(
            currency=result.currency,
            entries=[
                {
                    "email": e.email,
                    "order_count": e.order_count,
                    "sales_total": str(e.sales_total),
                }
                for e in result.entries[:_AI_ROW_LIMIT]
            ],
        )


class GetSupplierReliabilityArgs(ToolArgs):
    supplier: str | None = Field(
        default=None,
        max_length=200,
        description="Optional supplier name or id. Omit for all suppliers.",
    )
    start: datetime | None = None
    end: datetime | None = None


class GetSupplierReliabilityTool(OwnerTool):
    name = "get_supplier_reliability"
    description = (
        "Get a supplier's on-time delivery rate and outstanding payables "
        "bucketed by how overdue they are. Use for questions like 'is this "
        "supplier reliable' or 'what do we owe and how overdue is it'."
    )
    args_model = GetSupplierReliabilityArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetSupplierReliabilityArgs)
        supplier_id = None
        if args.supplier is not None:
            try:
                supplier_id = await _resolve_supplier_id(ctx, args.supplier)
            except SupplierNotFoundException:
                return ToolResult.failure(
                    f"No supplier matching '{args.supplier}' was found in this store."
                )
        service = SupplierReportService(ctx.session)
        on_time = await service.on_time_delivery(
            ctx.auth, supplier_id=supplier_id, start=args.start, end=args.end
        )
        aging = await service.outstanding_aging(ctx.auth)
        return ToolResult.success(
            received_with_expectation=on_time.received_with_expectation,
            on_time_count=on_time.on_time_count,
            on_time_rate=str(on_time.on_time_rate) if on_time.on_time_rate else None,
            outstanding_aging=[
                {"label": b.label, "amount": str(b.amount)} for b in aging.buckets
            ],
        )


class GetStockLedgerArgs(ToolArgs):
    start: datetime | None = None
    end: datetime | None = None


class GetStockLedgerTool(OwnerTool):
    name = "get_stock_ledger"
    description = (
        "Get the raw stock movement ledger across every product: sales, "
        "purchase receipts, manual adjustments, restocks. Use for 'what "
        "happened to stock recently' questions store-wide (for one "
        "product's history, use get_stock_movement_history instead)."
    )
    args_model = GetStockLedgerArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetStockLedgerArgs)
        result = await InventoryReportService(ctx.session).stock_ledger(
            ctx.auth, start=args.start, end=args.end, limit=_AI_ROW_LIMIT
        )
        return ToolResult.success(
            truncated=result.truncated,
            items=[
                {
                    "product_name": e.product_name,
                    "quantity_delta": str(e.quantity_delta),
                    "reason": e.reason.value,
                    "created_at": e.created_at.isoformat(),
                }
                for e in result.items
            ],
        )


class GetBusinessInsightsTool(OwnerTool):
    name = "get_business_insights"
    description = (
        "Get a short list of things the owner should pay attention to right "
        "now — low/out-of-stock risk, overdue supplier payments — each with "
        "the underlying evidence. Use for open-ended 'what should I know / "
        "what needs my attention' questions."
    )
    args_model = ToolArgs

    async def run(self, ctx: OwnerToolContext, args: ToolArgs) -> ToolResult:
        result = await BusinessReportService(ctx.session).insights(ctx.auth)
        return ToolResult.success(
            insights=[
                {
                    "kind": i.kind,
                    "title": i.title,
                    "detail": i.detail,
                    "evidence": i.evidence,
                }
                for i in result.insights
            ]
        )
