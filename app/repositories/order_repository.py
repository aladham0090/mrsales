"""Order data access — Sections 16, 47, 50.

Orders have two legitimate owners: the customer who placed them and the store
that fulfils them. Every accessor is scoped to one or the other; there is no
unscoped `get_order(id)`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Row, func, select
from sqlalchemy.orm import selectinload

from app.core.enums import OrderStatus
from app.models.order import Order
from app.models.order_item import OrderItem
from app.repositories.base import BaseRepository, TenantRepository


class OrderRepository(TenantRepository[Order]):
    model = Order

    # --- store side ---------------------------------------------------------

    async def get_for_store(
        self, order_id: uuid.UUID, store_id: uuid.UUID
    ) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.id == order_id, Order.store_id == store_id)
            .options(selectinload(Order.items))
        )
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: OrderStatus | None = None,
    ) -> Sequence[Order]:
        stmt = select(Order).where(Order.store_id == store_id)
        if status is not None:
            stmt = stmt.where(Order.status == status)
        stmt = (
            stmt.options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store(
        self, store_id: uuid.UUID, *, status: OrderStatus | None = None
    ) -> int:
        stmt = select(func.count()).select_from(Order).where(Order.store_id == store_id)
        if status is not None:
            stmt = stmt.where(Order.status == status)
        return await self._count(stmt)

    # --- customer side ------------------------------------------------------

    async def get_for_customer(
        self, order_id: uuid.UUID, customer_id: uuid.UUID
    ) -> Order | None:
        stmt = (
            select(Order)
            .where(Order.id == order_id, Order.customer_id == customer_id)
            .options(selectinload(Order.items))
        )
        return await self._first(stmt)

    async def list_for_customer(
        self, customer_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[Order]:
        stmt = (
            select(Order)
            .where(Order.customer_id == customer_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_customer(self, customer_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(Order)
            .where(Order.customer_id == customer_id)
        )
        return await self._count(stmt)

    # --- idempotency (Section 16) ------------------------------------------

    async def get_by_idempotency_key(
        self, customer_id: uuid.UUID, idempotency_key: str
    ) -> Order | None:
        """Backs both the pre-check and the post-IntegrityError re-read."""
        stmt = (
            select(Order)
            .where(
                Order.customer_id == customer_id,
                Order.idempotency_key == idempotency_key,
            )
            .options(selectinload(Order.items))
        )
        return await self._first(stmt)

    # --- reporting (Section 50) --------------------------------------------

    async def sales_summary(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        statuses: Sequence[OrderStatus] | None = None,
    ) -> Row:
        """Deterministic aggregate: the AI may summarise this, never invent it."""
        stmt = select(
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.subtotal), 0).label("subtotal"),
            func.coalesce(func.sum(Order.discount_total), 0).label("discount_total"),
            func.coalesce(func.sum(Order.delivery_fee), 0).label("delivery_fee"),
            func.coalesce(func.sum(Order.total), 0).label("revenue"),
            # A store's orders are effectively always one currency in
            # practice (Section 9's per-product currency defaults to the
            # platform default); any() is exact when that holds and at
            # worst picks one of several when it doesn't, same as `revenue`
            # would already be nonsensical to sum across currencies.
            func.max(Order.currency).label("currency"),
        ).where(Order.store_id == store_id)
        stmt = self._apply_window(stmt, start, end, statuses)
        result = await self._session.execute(stmt)
        return result.one()

    async def status_breakdown(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Sequence[Row]:
        stmt = (
            select(Order.status, func.count(Order.id).label("order_count"))
            .where(Order.store_id == store_id)
            .group_by(Order.status)
        )
        stmt = self._apply_window(stmt, start, end, None)
        result = await self._session.execute(stmt)
        return result.all()

    async def top_products(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        statuses: Sequence[OrderStatus] | None = None,
        limit: int = 10,
    ) -> Sequence[Row]:
        stmt = (
            select(
                OrderItem.product_id,
                OrderItem.product_name_snapshot.label("product_name"),
                func.sum(OrderItem.quantity).label("units_sold"),
                func.sum(OrderItem.line_total).label("revenue"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.store_id == store_id)
            .group_by(OrderItem.product_id, OrderItem.product_name_snapshot)
            .order_by(func.sum(OrderItem.line_total).desc())
            .limit(limit)
        )
        stmt = self._apply_window(stmt, start, end, statuses)
        result = await self._session.execute(stmt)
        return result.all()

    async def distinct_customer_count(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = select(func.count(func.distinct(Order.customer_id))).where(
            Order.store_id == store_id
        )
        stmt = self._apply_window(stmt, start, end, None)
        return await self._count(stmt)

    async def daily_revenue_series(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        statuses: Sequence[OrderStatus] | None = None,
    ) -> Sequence[Row]:
        """One row per calendar day (UTC) that had at least one qualifying
        order. The caller fills gaps for days with zero orders — a SQL
        generate_series would tie this to Postgres; the day boundaries stay
        deterministic here instead."""
        day = func.date_trunc("day", Order.created_at).label("day")
        stmt = (
            select(
                day,
                func.count(Order.id).label("order_count"),
                func.coalesce(func.sum(Order.total), 0).label("revenue"),
            )
            .where(Order.store_id == store_id)
            .group_by(day)
            .order_by(day)
        )
        stmt = self._apply_window(stmt, start, end, statuses)
        result = await self._session.execute(stmt)
        return result.all()

    async def iter_export_rows(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        status: OrderStatus | None = None,
    ):
        """Yields one row per order item, joined with its parent order, in
        creation order. Streamed by the caller rather than materialised as a
        list — an export can span a store's entire order history."""
        stmt = (
            select(
                Order.id.label("order_id"),
                Order.created_at,
                Order.status,
                Order.customer_id,
                Order.subtotal,
                Order.discount_total,
                Order.delivery_fee,
                Order.total,
                Order.currency,
                OrderItem.product_name_snapshot,
                OrderItem.quantity,
                OrderItem.unit_price_snapshot,
                OrderItem.discount_snapshot,
                OrderItem.line_total,
            )
            .select_from(Order)
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(Order.store_id == store_id)
            .order_by(Order.created_at, Order.id)
        )
        stmt = self._apply_window(stmt, start, end, [status] if status else None)
        result = await self._session.stream(stmt)
        async for row in result:
            yield row

    @staticmethod
    def _apply_window(stmt, start, end, statuses):
        if start is not None:
            stmt = stmt.where(Order.created_at >= start)
        if end is not None:
            stmt = stmt.where(Order.created_at < end)
        if statuses:
            stmt = stmt.where(Order.status.in_(list(statuses)))
        return stmt


class OrderItemRepository(BaseRepository[OrderItem]):
    """Items are reached through their order, which carries the tenant.

    Not a `TenantRepository`: `order_items` has no `store_id`, so the tenant
    filter is a join on `orders`. Every method still takes `store_id`.
    """

    model = OrderItem

    async def list_for_order(
        self, order_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[OrderItem]:
        stmt = (
            select(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.order_id == order_id, Order.store_id == store_id)
        )
        return await self._all(stmt)

    async def get_for_store(
        self, item_id: uuid.UUID, store_id: uuid.UUID
    ) -> OrderItem | None:
        stmt = (
            select(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.id == item_id, Order.store_id == store_id)
        )
        return await self._first(stmt)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[OrderItem]:
        stmt = (
            select(OrderItem)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.store_id == store_id)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)
