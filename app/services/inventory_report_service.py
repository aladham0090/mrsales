"""InventoryReportService — the stock side of reporting.

Thin aggregation over deterministic SQL, exactly like `ReportService`. This is
the single implementation behind both the dashboard button and the AI tool, so
the two can never drift apart.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import OrderStatus, StockFilter
from app.core.exceptions import ProductNotFoundException
from app.core.security import AuthContext
from app.models.product import Product
from app.repositories.inventory_report_repository import InventoryReportRepository
from app.repositories.inventory_repository import StockMovementRepository
from app.repositories.product_repository import ProductRepository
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
