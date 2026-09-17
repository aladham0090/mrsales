"""InventoryReportService — the stock side of reporting.

Thin aggregation over deterministic SQL, exactly like `ReportService`. This is
the single implementation behind both the dashboard button and the AI tool, so
the two can never drift apart.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import OrderStatus, StockFilter
from app.core.exceptions import ProductNotFoundException
from app.core.security import AuthContext
from app.models.product import Product
from app.repositories.inventory_report_repository import (
    InventoryReportRepository,
    ProductsReportRepository,
)
from app.repositories.inventory_repository import StockMovementRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.business_report import (
    ForecastResponse,
    PriceChangeEntry,
    ProductPerformanceEntry,
    ProductPerformanceResponse,
    ProductPriceHistoryResponse,
    ReplenishmentSuggestion,
    SlowMoverEntry,
    SlowMoversResponse,
    StockAgingEntry,
    StockAgingResponse,
    StockLedgerEntry,
    StockLedgerResponse,
)
from app.schemas.inventory_report import (
    InventoryDashboardResponse,
    InventorySummaryResponse,
    MovementTotalEntry,
    ProductStockEntry,
    ProductStockListResponse,
    ProductUnitsSoldResponse,
    StockMovementEntry,
    StockMovementHistoryResponse,
)

_ZERO = Decimal("0")
# Cancelled/failed orders never sold anything; unit counts exclude them, the
# same rule ReportService applies to revenue.
_SOLD_STATUSES = (
    OrderStatus.CONFIRMED,
    OrderStatus.PROCESSING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


class InventoryReportService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._reports = InventoryReportRepository(session)
        self._movements = StockMovementRepository(session)
        self._products = ProductRepository(session)
        self._products_report = ProductsReportRepository(session)

    async def dashboard(self, auth: AuthContext) -> InventoryDashboardResponse:
        store_id = auth.require_store_id()

        summary_row = await self._reports.stock_summary(store_id)
        value_row = await self._reports.stock_value(store_id)
        attention = await self._reports.products_needing_attention(store_id)

        return InventoryDashboardResponse(
            summary=InventorySummaryResponse(
                tracked_products=summary_row.tracked_products,
                total_units=summary_row.total_units,
                out_of_stock_count=summary_row.out_of_stock_count,
                low_stock_count=summary_row.low_stock_count,
                reorder_count=summary_row.reorder_count,
                stock_value=value_row.stock_value,
                currency=settings.default_currency,
            ),
            attention_products=[self._stock_entry(p) for p in attention],
        )

    async def stock_by_filter(
        self,
        auth: AuthContext,
        stock_filter: StockFilter,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> ProductStockListResponse:
        """Item 5: the report behind tapping "units in stock" / "low stock" /
        "out of stock" on the inventory dashboard — no stock-value figure
        here, only the product list, per the owner's spec."""
        store_id = auth.require_store_id()
        rows = await self._reports.product_stock_by_filter(
            store_id, stock_filter, limit=limit, offset=offset
        )
        total = await self._reports.count_product_stock_by_filter(
            store_id, stock_filter
        )
        return ProductStockListResponse(
            items=[self._stock_entry(p) for p in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def units_sold_for_product(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> ProductUnitsSoldResponse:
        store_id = auth.require_store_id()
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()

        row = await self._reports.units_sold_for_product(
            store_id, product.id, start=start, end=end, statuses=_SOLD_STATUSES
        )
        return ProductUnitsSoldResponse(
            product_id=product.id,
            product_name=product.name,
            units_sold=int(row.units_sold or 0),
            revenue=row.revenue,
            order_count=int(row.order_count or 0),
            stock_quantity=product.stock_quantity,
        )

    async def movement_history(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> StockMovementHistoryResponse:
        store_id = auth.require_store_id()
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()

        totals = await self._reports.movement_totals_for_product(
            store_id, product.id, start=start, end=end
        )
        movements = await self._movements.list_for_product(
            store_id, product.id, start=start, end=end, limit=limit, offset=offset
        )
        return StockMovementHistoryResponse(
            product_id=product.id,
            product_name=product.name,
            current_quantity=product.stock_quantity,
            totals_by_reason=[
                MovementTotalEntry(
                    reason=row.reason,
                    net_quantity=row.net_quantity,
                    movement_count=row.movement_count,
                )
                for row in totals
            ],
            movements=[StockMovementEntry.model_validate(m) for m in movements],
        )

    _INVENTORY_EXPORT_HEADERS = (
        "product_id",
        "product_name",
        "sku",
        "stock_quantity",
        "low_stock_threshold",
        "reorder_point",
        "track_inventory",
        "is_out_of_stock",
        "is_low_stock",
        "needs_reorder",
    )

    async def export_inventory_rows(
        self, auth: AuthContext
    ) -> tuple[tuple[str, ...], list[list]]:
        """Header row + current stock, one row per product, for any export
        format."""
        store_id = auth.require_store_id()
        rows: list[list] = []
        for product in await self._reports.product_stock_rows(store_id):
            entry = self._stock_entry(product)
            rows.append(
                [
                    str(entry.product_id),
                    entry.product_name,
                    entry.sku or "",
                    entry.stock_quantity,
                    entry.low_stock_threshold
                    if entry.low_stock_threshold is not None
                    else "",
                    entry.reorder_point if entry.reorder_point is not None else "",
                    entry.track_inventory,
                    entry.is_out_of_stock,
                    entry.is_low_stock,
                    entry.needs_reorder,
                ]
            )
        return self._INVENTORY_EXPORT_HEADERS, rows

    async def export_stock_by_filter_rows(
        self, auth: AuthContext, stock_filter: StockFilter
    ) -> tuple[tuple[str, ...], list[list]]:
        """Header row + every product matching one stock filter, unpaged —
        the full report behind a dashboard tile's download button."""
        store_id = auth.require_store_id()
        rows: list[list] = []
        for product in await self._reports.product_stock_by_filter(
            store_id, stock_filter, limit=10_000, offset=0
        ):
            entry = self._stock_entry(product)
            rows.append(
                [
                    str(entry.product_id),
                    entry.product_name,
                    entry.sku or "",
                    entry.stock_quantity,
                    entry.low_stock_threshold
                    if entry.low_stock_threshold is not None
                    else "",
                    entry.reorder_point if entry.reorder_point is not None else "",
                ]
            )
        return (
            (
                "product_id",
                "product_name",
                "sku",
                "stock_quantity",
                "low_stock_threshold",
                "reorder_point",
            ),
            rows,
        )

    async def export_inventory_csv(self, auth: AuthContext) -> str:
        """Current stock, one row per product. Built in-memory while the
        request's session is open, matching `export_orders_csv`."""
        headers, rows = await self.export_inventory_rows(auth)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(headers)
        writer.writerows(rows)
        return buffer.getvalue()

    # --- report #5 extensions: ledger / aging / forecast (SQL round) --------

    async def stock_ledger(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> StockLedgerResponse:
        store_id = auth.require_store_id()
        rows = await self._reports.stock_ledger(
            store_id, start=start, end=end, limit=limit, offset=offset
        )
        total = await self._reports.count_stock_ledger(store_id, start=start, end=end)
        return StockLedgerResponse(
            items=[
                StockLedgerEntry(
                    id=row.id,
                    product_id=row.product_id,
                    product_name=row.product_name,
                    quantity_delta=row.quantity_delta,
                    reason=row.reason,
                    resulting_quantity=row.resulting_quantity,
                    created_at=row.created_at,
                )
                for row in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
            truncated=total > offset + len(rows),
        )

    async def stock_aging(
        self, auth: AuthContext, *, limit: int = 25, offset: int = 0
    ) -> StockAgingResponse:
        store_id = auth.require_store_id()
        rows = await self._reports.stock_aging(store_id, limit=limit, offset=offset)
        now = datetime.now(timezone.utc)
        items = [
            StockAgingEntry(
                product_id=row.product_id,
                product_name=row.product_name,
                stock_quantity=row.stock_quantity,
                last_inbound_at=row.last_inbound_at,
                days_since_inbound=(
                    (now - row.last_inbound_at).days
                    if row.last_inbound_at is not None
                    else None
                ),
            )
            for row in rows
        ]
        # `stock_aging`'s query already scopes to tracked, non-deleted
        # products; a dedicated count call would just repeat that predicate,
        # so this page reports what it fetched rather than a second query
        # purely to detect a same-size next page.
        return StockAgingResponse(
            items=items,
            total=len(items) + offset,
            limit=limit,
            offset=offset,
            truncated=len(items) == limit,
        )

    async def forecast(
        self,
        auth: AuthContext,
        *,
        lookback_days: int = 30,
        forecast_horizon_days: int = 14,
    ) -> ForecastResponse:
        """Section 5's simple forecast: current stock + confirmed incoming
        minus expected demand over the horizon, flagged when it goes
        negative. Demand is estimated from the trailing `lookback_days` of
        actual sales, scaled to a daily rate — a deliberately simple model,
        not a statistical one."""
        store_id = auth.require_store_id()
        demand_rows = await self._reports.recent_demand_rate(
            store_id, lookback_days=lookback_days
        )
        incoming = await self._reports.incoming_by_product(store_id)

        at_risk: list[ReplenishmentSuggestion] = []
        for row in demand_rows:
            product_id = row["product_id"]
            product = await self._products.get_for_store(product_id, store_id)
            if product is None or not product.track_inventory:
                continue
            daily_demand = Decimal(row["units_sold"]) / Decimal(lookback_days)
            if daily_demand <= _ZERO:
                continue
            product_incoming = incoming.get(product_id, _ZERO)
            projected = (
                product.stock_quantity
                + product_incoming
                - daily_demand * forecast_horizon_days
            )
            if projected < _ZERO:
                at_risk.append(
                    ReplenishmentSuggestion(
                        product_id=product_id,
                        product_name=product.name,
                        current_stock=product.stock_quantity,
                        incoming=product_incoming,
                        average_daily_demand=daily_demand.quantize(Decimal("0.01")),
                        forecast_horizon_days=forecast_horizon_days,
                        projected_stock=projected.quantize(Decimal("0.01")),
                        suggested_reorder_qty=(-projected).quantize(Decimal("1")),
                    )
                )

        at_risk.sort(key=lambda r: r.projected_stock)
        return ForecastResponse(
            lookback_days=lookback_days,
            forecast_horizon_days=forecast_horizon_days,
            at_risk=at_risk,
        )

    # --- report #6: Products (SQL round) -------------------------------------

    async def product_performance(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> ProductPerformanceResponse:
        store_id = auth.require_store_id()
        rows = await self._products_report.product_performance(
            store_id, start=start, end=end, limit=limit, offset=offset
        )
        return ProductPerformanceResponse(
            currency=settings.default_currency,
            items=[
                ProductPerformanceEntry(
                    product_id=row["product_id"],
                    product_name=row["product_name"],
                    sku=row["sku"],
                    units_sold=row["units_sold"],
                    revenue=row["revenue"],
                    cogs=row["cogs"],
                    gross_profit=row["gross_profit"],
                )
                for row in rows
            ],
            total=len(rows) + offset,
            limit=limit,
            offset=offset,
            truncated=len(rows) == limit,
        )

    async def slow_movers(
        self,
        auth: AuthContext,
        *,
        idle_days: int = 30,
        limit: int = 25,
        offset: int = 0,
    ) -> SlowMoversResponse:
        store_id = auth.require_store_id()
        rows = await self._products_report.slow_movers(
            store_id, idle_days=idle_days, limit=limit, offset=offset
        )
        return SlowMoversResponse(
            items=[
                SlowMoverEntry(
                    product_id=row.product_id,
                    product_name=row.product_name,
                    stock_quantity=row.stock_quantity,
                    last_sale_at=row.last_sale_at,
                    idle_days_threshold=idle_days,
                )
                for row in rows
            ],
            total=len(rows) + offset,
            limit=limit,
            offset=offset,
            truncated=len(rows) == limit,
        )

    _PRODUCT_PERFORMANCE_EXPORT_HEADERS = (
        "product_id",
        "product_name",
        "sku",
        "units_sold",
        "revenue",
        "cogs",
        "gross_profit",
    )

    async def export_product_performance_rows(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        store_id = auth.require_store_id()
        rows = await self._products_report.product_performance(
            store_id, start=start, end=end, limit=10_000, offset=0
        )
        return self._PRODUCT_PERFORMANCE_EXPORT_HEADERS, [
            [
                str(r["product_id"]),
                r["product_name"],
                r["sku"] or "",
                r["units_sold"],
                r["revenue"],
                r["cogs"],
                r["gross_profit"],
            ]
            for r in rows
        ]

    _SLOW_MOVERS_EXPORT_HEADERS = (
        "product_id",
        "product_name",
        "stock_quantity",
        "last_sale_at",
    )

    async def export_slow_movers_rows(
        self, auth: AuthContext, *, idle_days: int = 30
    ) -> tuple[tuple[str, ...], list[list]]:
        store_id = auth.require_store_id()
        rows = await self._products_report.slow_movers(
            store_id, idle_days=idle_days, limit=10_000, offset=0
        )
        return self._SLOW_MOVERS_EXPORT_HEADERS, [
            [
                str(row.product_id),
                row.product_name,
                row.stock_quantity,
                row.last_sale_at.isoformat() if row.last_sale_at else "",
            ]
            for row in rows
        ]

    _STOCK_LEDGER_EXPORT_HEADERS = (
        "product_name",
        "quantity_delta",
        "reason",
        "resulting_quantity",
        "created_at",
    )

    async def export_stock_ledger_rows(
        self,
        auth: AuthContext,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> tuple[tuple[str, ...], list[list]]:
        store_id = auth.require_store_id()
        rows = await self._reports.stock_ledger(
            store_id, start=start, end=end, limit=10_000, offset=0
        )
        return self._STOCK_LEDGER_EXPORT_HEADERS, [
            [
                row.product_name,
                row.quantity_delta,
                row.reason.value,
                row.resulting_quantity,
                row.created_at.isoformat(),
            ]
            for row in rows
        ]

    async def price_history(
        self, auth: AuthContext, product_id: uuid.UUID, *, limit: int = 25
    ) -> ProductPriceHistoryResponse:
        store_id = auth.require_store_id()
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()
        rows = await self._products_report.price_history_for_product(
            store_id, product_id, limit=limit
        )
        return ProductPriceHistoryResponse(
            product_id=product.id,
            product_name=product.name,
            changes=[PriceChangeEntry.model_validate(r) for r in rows],
        )

    @staticmethod
    def _stock_entry(product: Product) -> ProductStockEntry:
        """Flags are derived here, never stored: thresholds can change at any
        time and a persisted flag would go stale."""
        quantity = Decimal(product.stock_quantity)
        threshold = product.low_stock_threshold
        reorder = product.reorder_point
        return ProductStockEntry(
            product_id=product.id,
            product_name=product.name,
            sku=product.sku,
            stock_quantity=quantity,
            low_stock_threshold=threshold,
            reorder_point=reorder,
            track_inventory=product.track_inventory,
            is_out_of_stock=product.track_inventory and quantity <= _ZERO,
            is_low_stock=(
                product.track_inventory
                and threshold is not None
                and quantity <= Decimal(threshold)
            ),
            needs_reorder=(
                product.track_inventory
                and reorder is not None
                and quantity <= Decimal(reorder)
            ),
        )
