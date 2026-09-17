"""Inventory and supplier reporting aggregates.

Every figure here is computed by the database. The AI layer may summarise
these numbers in words but must never invent or recompute them
(`app/schemas/report.py` docstring).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Row, and_, func, or_, select

from app.core.enums import (
    OrderStatus,
    PurchaseOrderStatus,
    StockFilter,
    StockMovementReason,
)
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product import Product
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
