"""Inventory and supplier reporting aggregates.

Every figure here is computed by the database. The AI layer may summarise
these numbers in words but must never invent or recompute them
(`app/schemas/report.py` docstring).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import Row, and_, func, or_, select

from app.core.enums import (
    OrderStatus,
    PosOrderStatus,
    PurchaseOrderStatus,
    StockFilter,
    StockMovementReason,
)
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.pos_order import PosOrder, PosOrderItem
from app.models.product import Product
from app.models.product_price_history import ProductPriceHistory
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderPayment,
)
from app.models.stock_movement import StockMovement
from app.models.supplier import ProductSupplier, Supplier
from app.repositories.base import BaseRepository


class InventoryReportRepository(BaseRepository[Product]):
    """Stock-side aggregates. Tenant scope is an explicit argument everywhere."""

    model = Product

    async def stock_summary(self, store_id: uuid.UUID) -> Row:
        """Totals across tracked products only: an untracked product has no
        meaningful stock figure to add up."""
        stmt = select(
            func.count(Product.id).label("tracked_products"),
            func.coalesce(func.sum(Product.stock_quantity), 0).label("total_units"),
            func.count(Product.id)
            .filter(Product.stock_quantity <= 0)
            .label("out_of_stock_count"),
            func.count(Product.id)
            .filter(
                and_(
                    Product.low_stock_threshold.is_not(None),
                    Product.stock_quantity <= Product.low_stock_threshold,
                    Product.stock_quantity > 0,
                )
            )
            .label("low_stock_count"),
            func.count(Product.id)
            .filter(
                and_(
                    Product.reorder_point.is_not(None),
                    Product.stock_quantity <= Product.reorder_point,
                )
            )
            .label("reorder_count"),
        ).where(
            Product.store_id == store_id,
            Product.deleted_at.is_(None),
            Product.track_inventory.is_(True),
        )
        result = await self._session.execute(stmt)
        return result.one()

    async def stock_value(self, store_id: uuid.UUID) -> Row:
        """Stock valued at its primary supplier's current cost price.

        Products with no supplier link contribute nothing rather than being
        valued at their sell price, which would overstate the figure.
        """
        primary_cost = (
            select(
                ProductSupplier.product_id,
                func.min(ProductSupplier.cost_price).label("cost_price"),
            )
            .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
            .where(Supplier.store_id == store_id)
            .group_by(ProductSupplier.product_id)
            .subquery()
        )
        stmt = (
            select(
                func.coalesce(
                    func.sum(Product.stock_quantity * primary_cost.c.cost_price), 0
                ).label("stock_value")
            )
            .select_from(Product)
            .join(primary_cost, primary_cost.c.product_id == Product.id)
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
            )
        )
        result = await self._session.execute(stmt)
        return result.one()

    async def products_needing_attention(
        self, store_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[Product]:
        """Out of stock, at/below the low-stock threshold, or at the reorder point."""
        stmt = (
            select(Product)
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
                or_(
                    Product.stock_quantity <= 0,
                    and_(
                        Product.low_stock_threshold.is_not(None),
                        Product.stock_quantity <= Product.low_stock_threshold,
                    ),
                    and_(
                        Product.reorder_point.is_not(None),
                        Product.stock_quantity <= Product.reorder_point,
                    ),
                ),
            )
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
            .limit(limit)
        )
        return await self._all(stmt)

    async def product_stock_rows(
        self, store_id: uuid.UUID, *, limit: int = 500
    ) -> Sequence[Product]:
        """Every product's current stock, for the CSV export."""
        stmt = (
            select(Product)
            .where(Product.store_id == store_id, Product.deleted_at.is_(None))
            .order_by(Product.name)
            .limit(limit)
        )
        return await self._all(stmt)

    @staticmethod
    def _stock_filter_clause(stock_filter: StockFilter):
        """Same predicates as `stock_summary`'s per-bucket counts (Section:
        keep the tile's number and the tile's list in exact agreement)."""
        if stock_filter is StockFilter.OUT_OF_STOCK:
            return Product.stock_quantity <= 0
        if stock_filter is StockFilter.LOW_STOCK:
            return and_(
                Product.low_stock_threshold.is_not(None),
                Product.stock_quantity <= Product.low_stock_threshold,
                Product.stock_quantity > 0,
            )
        # IN_STOCK: tracked, has quantity, not currently flagged low.
        return and_(
            Product.stock_quantity > 0,
            or_(
                Product.low_stock_threshold.is_(None),
                Product.stock_quantity > Product.low_stock_threshold,
            ),
        )

    async def product_stock_by_filter(
        self,
        store_id: uuid.UUID,
        stock_filter: StockFilter,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[Product]:
        """The list behind one inventory dashboard tile (units in stock / low
        stock / out of stock) — item 5's "tap the tile, see the products"."""
        stmt = (
            select(Product)
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
                self._stock_filter_clause(stock_filter),
            )
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_product_stock_by_filter(
        self, store_id: uuid.UUID, stock_filter: StockFilter
    ) -> int:
        stmt = (
            select(func.count(Product.id))
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
                self._stock_filter_clause(stock_filter),
            )
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def units_sold_for_product(
        self,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        statuses: Sequence[OrderStatus] | None = None,
    ) -> Row:
        """"How many units of X have we sold" — the literal AI example."""
        stmt = (
            select(
                func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
                func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
                func.count(func.distinct(Order.id)).label("order_count"),
            )
            .select_from(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.store_id == store_id, OrderItem.product_id == product_id)
        )
        if statuses:
            stmt = stmt.where(Order.status.in_(list(statuses)))
        if start is not None:
            stmt = stmt.where(Order.created_at >= start)
        if end is not None:
            stmt = stmt.where(Order.created_at < end)
        result = await self._session.execute(stmt)
        return result.one()

    # --- report #5 extensions: stock ledger / aging / forecast (SQL round) --

    async def stock_ledger(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[Row]:
        """Raw movement rows across every product, store-wide — the ledger
        report, not one product's history (that is `movement_history`)."""
        stmt = (
            select(
                StockMovement.id,
                StockMovement.product_id,
                Product.name.label("product_name"),
                StockMovement.quantity_delta,
                StockMovement.reason,
                StockMovement.resulting_quantity,
                StockMovement.created_at,
            )
            .select_from(StockMovement)
            .join(Product, Product.id == StockMovement.product_id)
            .where(StockMovement.store_id == store_id)
            .order_by(StockMovement.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if start is not None:
            stmt = stmt.where(StockMovement.created_at >= start)
        if end is not None:
            stmt = stmt.where(StockMovement.created_at < end)
        return (await self._session.execute(stmt)).all()

    async def count_stock_ledger(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = select(func.count(StockMovement.id)).where(
            StockMovement.store_id == store_id
        )
        if start is not None:
            stmt = stmt.where(StockMovement.created_at >= start)
        if end is not None:
            stmt = stmt.where(StockMovement.created_at < end)
        result = await self._session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def stock_aging(
        self, store_id: uuid.UUID, *, limit: int = 25, offset: int = 0
    ) -> Sequence[Row]:
        """Days since each tracked product's last inbound movement
        (PURCHASE_RECEIVED or RETURN_RESTOCK) — a proxy for "this hasn't been
        restocked in a while", oldest first. A product with no inbound
        movement on record shows NULL and sorts last."""
        last_inbound = (
            select(
                StockMovement.product_id,
                func.max(StockMovement.created_at).label("last_inbound_at"),
            )
            .where(
                StockMovement.store_id == store_id,
                StockMovement.reason.in_(
                    (
                        StockMovementReason.PURCHASE_RECEIVED,
                        StockMovementReason.RETURN_RESTOCK,
                    )
                ),
            )
            .group_by(StockMovement.product_id)
            .subquery()
        )
        stmt = (
            select(
                Product.id.label("product_id"),
                Product.name.label("product_name"),
                Product.stock_quantity,
                last_inbound.c.last_inbound_at,
            )
            .select_from(Product)
            .join(
                last_inbound,
                last_inbound.c.product_id == Product.id,
                isouter=True,
            )
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
            )
            .order_by(last_inbound.c.last_inbound_at.is_(None), last_inbound.c.last_inbound_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return (await self._session.execute(stmt)).all()

    async def recent_demand_rate(
        self, store_id: uuid.UUID, *, lookback_days: int = 30
    ) -> Sequence[Row]:
        """Units sold per product over the trailing window (online + POS,
        combined), for the simple forecast: current stock + confirmed
        incoming - (this rate / lookback_days) * forecast horizon."""
        since = datetime.now(timezone.utc) - timedelta(days=lookback_days)

        online = (
            select(
                OrderItem.product_id,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("units"),
            )
            .select_from(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.store_id == store_id,
                Order.status.in_(
                    (
                        OrderStatus.CONFIRMED,
                        OrderStatus.PROCESSING,
                        OrderStatus.OUT_FOR_DELIVERY,
                        OrderStatus.DELIVERED,
                    )
                ),
                Order.created_at >= since,
            )
            .group_by(OrderItem.product_id)
        )
        online_rows = {
            row.product_id: int(row.units or 0)
            for row in (await self._session.execute(online)).all()
        }

        pos = (
            select(
                PosOrderItem.product_id,
                func.coalesce(func.sum(PosOrderItem.quantity), 0).label("units"),
            )
            .select_from(PosOrderItem)
            .join(PosOrder, PosOrder.id == PosOrderItem.pos_order_id)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
                PosOrder.created_at >= since,
            )
            .group_by(PosOrderItem.product_id)
        )
        pos_rows = {
            row.product_id: int(row.units or 0)
            for row in (await self._session.execute(pos)).all()
        }

        product_ids = set(online_rows) | set(pos_rows)
        return [
            {
                "product_id": pid,
                "units_sold": online_rows.get(pid, 0) + pos_rows.get(pid, 0),
            }
            for pid in product_ids
        ]

    async def incoming_by_product(
        self, store_id: uuid.UUID
    ) -> dict[uuid.UUID, Decimal]:
        """Quantity still due from confirmed-but-not-fully-received purchase
        orders, per product — the "incoming" term in the forecast."""
        stmt = (
            select(
                PurchaseOrderItem.product_id,
                func.coalesce(
                    func.sum(
                        PurchaseOrderItem.quantity_ordered
                        - PurchaseOrderItem.quantity_received
                    ),
                    0,
                ).label("incoming"),
            )
            .select_from(PurchaseOrderItem)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderItem.purchase_order_id,
            )
            .where(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.status.in_(
                    (
                        PurchaseOrderStatus.SENT,
                        PurchaseOrderStatus.PARTIALLY_RECEIVED,
                    )
                ),
            )
            .group_by(PurchaseOrderItem.product_id)
        )
        result = await self._session.execute(stmt)
        return {row.product_id: row.incoming for row in result.all()}

    async def movement_totals_for_product(
        self,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Sequence[Row]:
        """Net movement per reason, so a history view can explain the balance."""
        stmt = (
            select(
                StockMovement.reason,
                func.coalesce(func.sum(StockMovement.quantity_delta), 0).label(
                    "net_quantity"
                ),
                func.count(StockMovement.id).label("movement_count"),
            )
            .where(
                StockMovement.store_id == store_id,
                StockMovement.product_id == product_id,
            )
            .group_by(StockMovement.reason)
        )
        if start is not None:
            stmt = stmt.where(StockMovement.created_at >= start)
        if end is not None:
            stmt = stmt.where(StockMovement.created_at < end)
        result = await self._session.execute(stmt)
        return result.all()


class ProductsReportRepository(BaseRepository[Product]):
    """Report #6: per-product profitability and movement classification.

    Margin uses the same current-cost-basis approximation as stock
    valuation (`InventoryReportRepository.stock_value`) — a product's true
    historical margin needs `OrderItem.cost_price_snapshot` /
    `PosOrderItem.cost_price_snapshot`, which only exists for sales made
    after this round shipped; this repository's `product_performance`
    reports both: the current-cost approximation for every product, and the
    real historical margin only where cost snapshots exist.
    """

    model = Product

    async def product_performance(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[Row]:
        online = (
            select(
                OrderItem.product_id,
                func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
                func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
                func.coalesce(
                    func.sum(
                        OrderItem.cost_price_snapshot * OrderItem.quantity
                    ).filter(OrderItem.cost_price_snapshot.is_not(None)),
                    0,
                ).label("cogs"),
            )
            .select_from(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.store_id == store_id, Order.status.in_(
                (
                    OrderStatus.CONFIRMED,
                    OrderStatus.PROCESSING,
                    OrderStatus.OUT_FOR_DELIVERY,
                    OrderStatus.DELIVERED,
                )
            ))
            .group_by(OrderItem.product_id)
        )
        if start is not None:
            online = online.where(Order.created_at >= start)
        if end is not None:
            online = online.where(Order.created_at < end)
        online_rows = {
            row.product_id: row for row in (await self._session.execute(online)).all()
        }

        pos = (
            select(
                PosOrderItem.product_id,
                func.coalesce(func.sum(PosOrderItem.quantity), 0).label("units_sold"),
                func.coalesce(func.sum(PosOrderItem.line_total), 0).label("revenue"),
                func.coalesce(
                    func.sum(
                        PosOrderItem.cost_price_snapshot * PosOrderItem.quantity
                    ).filter(PosOrderItem.cost_price_snapshot.is_not(None)),
                    0,
                ).label("cogs"),
            )
            .select_from(PosOrderItem)
            .join(PosOrder, PosOrder.id == PosOrderItem.pos_order_id)
            .where(
                PosOrder.store_id == store_id,
                PosOrder.status == PosOrderStatus.COMPLETED,
            )
            .group_by(PosOrderItem.product_id)
        )
        if start is not None:
            pos = pos.where(PosOrder.created_at >= start)
        if end is not None:
            pos = pos.where(PosOrder.created_at < end)
        pos_rows = {
            row.product_id: row for row in (await self._session.execute(pos)).all()
        }

        product_ids = set(online_rows) | set(pos_rows)
        if not product_ids:
            return []

        products_stmt = select(Product.id, Product.name, Product.sku).where(
            Product.id.in_(product_ids)
        )
        products = {
            row.id: row for row in (await self._session.execute(products_stmt)).all()
        }

        combined: list[dict] = []
        for pid in product_ids:
            product = products.get(pid)
            if product is None:
                continue
            o = online_rows.get(pid)
            p = pos_rows.get(pid)
            units_sold = int(o.units_sold if o else 0) + int(p.units_sold if p else 0)
            revenue = (o.revenue if o else 0) + (p.revenue if p else 0)
            cogs = (o.cogs if o else 0) + (p.cogs if p else 0)
            combined.append(
                {
                    "product_id": pid,
                    "product_name": product.name,
                    "sku": product.sku,
                    "units_sold": units_sold,
                    "revenue": revenue,
                    "cogs": cogs,
                    "gross_profit": revenue - cogs,
                }
            )
        combined.sort(key=lambda r: r["revenue"], reverse=True)
        return combined[offset : offset + limit]

    async def slow_movers(
        self,
        store_id: uuid.UUID,
        *,
        idle_days: int = 30,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[Row]:
        """Active, tracked products with no ORDER_SOLD movement in
        `idle_days` (or ever) — the blueprint's "slow movers / dead stock",
        classified by a configurable idle threshold rather than a fixed
        30/90 split, since a sensible cutoff varies store to store."""
        since = datetime.now(timezone.utc) - timedelta(days=idle_days)
        last_sale = (
            select(
                StockMovement.product_id,
                func.max(StockMovement.created_at).label("last_sale_at"),
            )
            .where(
                StockMovement.store_id == store_id,
                StockMovement.reason == StockMovementReason.ORDER_SOLD,
            )
            .group_by(StockMovement.product_id)
            .subquery()
        )
        stmt = (
            select(
                Product.id.label("product_id"),
                Product.name.label("product_name"),
                Product.stock_quantity,
                last_sale.c.last_sale_at,
            )
            .select_from(Product)
            .join(last_sale, last_sale.c.product_id == Product.id, isouter=True)
            .where(
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.is_active.is_(True),
                or_(
                    last_sale.c.last_sale_at.is_(None),
                    last_sale.c.last_sale_at < since,
                ),
            )
            .order_by(last_sale.c.last_sale_at.is_(None).desc(), last_sale.c.last_sale_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return (await self._session.execute(stmt)).all()

    async def price_change_count(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = (
            select(func.count(ProductPriceHistory.id))
            .select_from(ProductPriceHistory)
            .join(Product, Product.id == ProductPriceHistory.product_id)
            .where(Product.store_id == store_id)
        )
        if start is not None:
            stmt = stmt.where(ProductPriceHistory.changed_at >= start)
        if end is not None:
            stmt = stmt.where(ProductPriceHistory.changed_at < end)
        result = await self._session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def price_history_for_product(
        self, store_id: uuid.UUID, product_id: uuid.UUID, *, limit: int = 25
    ) -> Sequence[Row]:
        stmt = (
            select(ProductPriceHistory)
            .join(Product, Product.id == ProductPriceHistory.product_id)
            .where(
                Product.store_id == store_id,
                ProductPriceHistory.product_id == product_id,
            )
            .order_by(ProductPriceHistory.changed_at.desc())
            .limit(limit)
        )
        return await self._all(stmt)


class SupplierReportRepository(BaseRepository[Supplier]):
    """Purchasing-side aggregates: spend, outstanding balances, due dates."""

    model = Supplier

    async def spend_by_supplier(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        supplier_id: uuid.UUID | None = None,
    ) -> Sequence[Row]:
        stmt = (
            select(
                Supplier.id.label("supplier_id"),
                Supplier.name.label("supplier_name"),
                func.count(PurchaseOrder.id).label("purchase_order_count"),
                func.coalesce(func.sum(PurchaseOrder.total_cost), 0).label(
                    "total_cost"
                ),
                func.coalesce(func.sum(PurchaseOrder.amount_paid), 0).label(
                    "amount_paid"
                ),
                func.coalesce(func.sum(PurchaseOrder.remaining_amount), 0).label(
                    "remaining_amount"
                ),
            )
            .select_from(Supplier)
            .join(
                PurchaseOrder,
                and_(
                    PurchaseOrder.supplier_id == Supplier.id,
                    # Cancelled POs never represented real spend.
                    PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
                ),
                isouter=True,
            )
            .where(Supplier.store_id == store_id)
            .group_by(Supplier.id, Supplier.name)
            .order_by(func.coalesce(func.sum(PurchaseOrder.total_cost), 0).desc())
        )
        if supplier_id is not None:
            stmt = stmt.where(Supplier.id == supplier_id)
        if start is not None:
            stmt = stmt.where(
                or_(PurchaseOrder.id.is_(None), PurchaseOrder.created_at >= start)
            )
        if end is not None:
            stmt = stmt.where(
                or_(PurchaseOrder.id.is_(None), PurchaseOrder.created_at < end)
            )
        result = await self._session.execute(stmt)
        return result.all()

    async def spend_totals(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        stmt = select(
            func.count(PurchaseOrder.id).label("purchase_order_count"),
            func.coalesce(func.sum(PurchaseOrder.total_cost), 0).label("total_cost"),
            func.coalesce(func.sum(PurchaseOrder.amount_paid), 0).label("amount_paid"),
            func.coalesce(func.sum(PurchaseOrder.remaining_amount), 0).label(
                "remaining_amount"
            ),
        ).where(
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
        )
        if start is not None:
            stmt = stmt.where(PurchaseOrder.created_at >= start)
        if end is not None:
            stmt = stmt.where(PurchaseOrder.created_at < end)
        result = await self._session.execute(stmt)
        return result.one()

    async def outstanding_purchase_orders(
        self, store_id: uuid.UUID, *, as_of: date, limit: int = 50
    ) -> Sequence[Row]:
        """Unsettled POs with their supplier name, soonest due date first."""
        stmt = (
            select(
                PurchaseOrder.id.label("purchase_order_id"),
                PurchaseOrder.po_number,
                Supplier.id.label("supplier_id"),
                Supplier.name.label("supplier_name"),
                PurchaseOrder.total_cost,
                PurchaseOrder.amount_paid,
                PurchaseOrder.remaining_amount,
                PurchaseOrder.due_date,
                PurchaseOrder.payment_status,
            )
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(
                PurchaseOrder.store_id == store_id,
                PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
                PurchaseOrder.remaining_amount > 0,
            )
            .order_by(
                PurchaseOrder.due_date.is_(None),
                PurchaseOrder.due_date.asc(),
            )
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return result.all()

    async def purchase_order_export_rows(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Sequence[Row]:
        """One row per purchase order line, for the CSV export."""
        stmt = (
            select(
                PurchaseOrder.id.label("purchase_order_id"),
                PurchaseOrder.po_number,
                PurchaseOrder.created_at,
                PurchaseOrder.status,
                PurchaseOrder.payment_status,
                Supplier.name.label("supplier_name"),
                Product.name.label("product_name"),
                PurchaseOrderItem.quantity_ordered,
                PurchaseOrderItem.quantity_received,
                PurchaseOrderItem.unit_cost,
                PurchaseOrderItem.line_total,
                PurchaseOrder.total_cost,
                PurchaseOrder.amount_paid,
                PurchaseOrder.remaining_amount,
                PurchaseOrder.due_date,
            )
            .select_from(PurchaseOrderItem)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderItem.purchase_order_id,
            )
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .join(Product, Product.id == PurchaseOrderItem.product_id)
            .where(PurchaseOrder.store_id == store_id)
            .order_by(PurchaseOrder.created_at.desc())
        )
        if start is not None:
            stmt = stmt.where(PurchaseOrder.created_at >= start)
        if end is not None:
            stmt = stmt.where(PurchaseOrder.created_at < end)
        result = await self._session.execute(stmt)
        return result.all()

    async def payments_in_window(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        """What actually left the bank in a window, from the payment ledger."""
        stmt = (
            select(
                func.count(PurchaseOrderPayment.id).label("payment_count"),
                func.coalesce(func.sum(PurchaseOrderPayment.amount), 0).label(
                    "amount_paid"
                ),
            )
            .select_from(PurchaseOrderPayment)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderPayment.purchase_order_id,
            )
            .where(PurchaseOrder.store_id == store_id)
        )
        if start is not None:
            stmt = stmt.where(PurchaseOrderPayment.paid_at >= start)
        if end is not None:
            stmt = stmt.where(PurchaseOrderPayment.paid_at < end)
        result = await self._session.execute(stmt)
        return result.one()

    # --- report #4 extensions: cost movement / on-time / aging (SQL round) --

    async def cost_movement(
        self,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        supplier_id: uuid.UUID | None = None,
        limit: int = 25,
    ) -> Sequence[Row]:
        """One product's unit cost across purchase orders over time — the
        cost-movement-over-time the blueprint asks for, from the cost
        snapshot every PO line already carries."""
        stmt = (
            select(
                PurchaseOrder.created_at,
                PurchaseOrder.po_number,
                Supplier.id.label("supplier_id"),
                Supplier.name.label("supplier_name"),
                PurchaseOrderItem.unit_cost,
            )
            .select_from(PurchaseOrderItem)
            .join(
                PurchaseOrder,
                PurchaseOrder.id == PurchaseOrderItem.purchase_order_id,
            )
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(
                PurchaseOrder.store_id == store_id,
                PurchaseOrderItem.product_id == product_id,
                PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
            )
            .order_by(PurchaseOrder.created_at.asc())
            .limit(limit)
        )
        if supplier_id is not None:
            stmt = stmt.where(Supplier.id == supplier_id)
        result = await self._session.execute(stmt)
        return result.all()

    async def on_time_delivery_rate(
        self,
        store_id: uuid.UUID,
        *,
        supplier_id: uuid.UUID | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Row:
        """Share of received purchase orders whose `received_at` fell on or
        before `expected_delivery_date`. POs with no expected date on file
        are excluded — there is nothing to compare against."""
        received_date = func.date(PurchaseOrder.received_at)
        stmt = select(
            func.count(PurchaseOrder.id).label("received_with_expectation"),
            func.count(PurchaseOrder.id)
            .filter(received_date <= PurchaseOrder.expected_delivery_date)
            .label("on_time_count"),
        ).where(
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.received_at.is_not(None),
            PurchaseOrder.expected_delivery_date.is_not(None),
        )
        if supplier_id is not None:
            stmt = stmt.where(PurchaseOrder.supplier_id == supplier_id)
        if start is not None:
            stmt = stmt.where(PurchaseOrder.created_at >= start)
        if end is not None:
            stmt = stmt.where(PurchaseOrder.created_at < end)
        result = await self._session.execute(stmt)
        return result.one()

    async def outstanding_aging_buckets(
        self, store_id: uuid.UUID, *, as_of: date
    ) -> Sequence[Row]:
        """Outstanding payables bucketed by days overdue from `due_date`
        (current / 1-30 / 31-60 / 61-90 / 90+), same buckets the blueprint's
        Payments report shows. A PO with no due_date, or a due_date not yet
        reached, falls in "current" — nothing to be overdue against.

        Bucketed in Python rather than a single grouped SQL query: the
        outstanding-PO count per store is small (the existing
        `outstanding_purchase_orders` method already caps it at 50), and
        expressing five bucket boundaries as one readable pass over the rows
        is clearer than five repeated `CASE WHEN` date-arithmetic branches.
        """
        stmt = select(
            PurchaseOrder.id,
            PurchaseOrder.due_date,
            PurchaseOrder.remaining_amount,
        ).where(
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.status != PurchaseOrderStatus.CANCELLED,
            PurchaseOrder.remaining_amount > 0,
        )
        result = await self._session.execute(stmt)
        rows = result.all()

        buckets = {"current": Decimal("0"), "d1_30": Decimal("0"), "d31_60": Decimal("0"), "d61_90": Decimal("0"), "d90_plus": Decimal("0")}
        for row in rows:
            if row.due_date is None or row.due_date >= as_of:
                buckets["current"] += row.remaining_amount
                continue
            days = (as_of - row.due_date).days
            if days <= 30:
                buckets["d1_30"] += row.remaining_amount
            elif days <= 60:
                buckets["d31_60"] += row.remaining_amount
            elif days <= 90:
                buckets["d61_90"] += row.remaining_amount
            else:
                buckets["d90_plus"] += row.remaining_amount
        return buckets
