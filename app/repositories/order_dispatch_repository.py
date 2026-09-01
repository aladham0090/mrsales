"""Delivery dispatch data access (V1.0.0.5)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.enums import DispatchStatus
from app.models.order import Order
from app.models.order_dispatch import OrderDispatch
from app.repositories.base import TenantRepository

# What the courier queue shows: not-yet-finished dispatches.
_OPEN_STATUSES = (
    DispatchStatus.PENDING,
    DispatchStatus.CLAIMED,
    DispatchStatus.PICKED_UP,
)


class OrderDispatchRepository(TenantRepository[OrderDispatch]):
    model = OrderDispatch

    async def get_by_order(self, order_id: uuid.UUID) -> OrderDispatch | None:
        stmt = select(OrderDispatch).where(OrderDispatch.order_id == order_id)
        return await self._first(stmt)

    async def get_for_store_with_order(
        self, dispatch_id: uuid.UUID, store_id: uuid.UUID
    ) -> OrderDispatch | None:
        stmt = (
            select(OrderDispatch)
            .where(
                OrderDispatch.id == dispatch_id,
                OrderDispatch.store_id == store_id,
            )
            .options(selectinload(OrderDispatch.order).selectinload(Order.items))
        )
        return await self._first(stmt)

    async def queue_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[OrderDispatch]:
        stmt = (
            select(OrderDispatch)
            .where(
                OrderDispatch.store_id == store_id,
                OrderDispatch.status.in_(_OPEN_STATUSES),
            )
            .options(selectinload(OrderDispatch.order).selectinload(Order.items))
            .order_by(OrderDispatch.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def assigned_to(
        self,
        store_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_done: bool = False,
    ) -> Sequence[OrderDispatch]:
        stmt = select(OrderDispatch).where(
            OrderDispatch.store_id == store_id,
            OrderDispatch.assigned_user_id == user_id,
        )
        if not include_done:
            stmt = stmt.where(OrderDispatch.status.in_(_OPEN_STATUSES))
        stmt = (
            stmt.options(
                selectinload(OrderDispatch.order).selectinload(Order.items)
            )
            .order_by(OrderDispatch.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def claim(
        self, dispatch_id: uuid.UUID, store_id: uuid.UUID, user_id: uuid.UUID
    ) -> int:
        """Conditional claim: only if still PENDING. rowcount 0 => lost the
        race (someone else claimed it) or not this store's."""
        from sqlalchemy import update

        stmt = (
            update(OrderDispatch)
            .where(
                OrderDispatch.id == dispatch_id,
                OrderDispatch.store_id == store_id,
                OrderDispatch.status == DispatchStatus.PENDING,
            )
            .values(
                status=DispatchStatus.CLAIMED,
                assigned_user_id=user_id,
                claimed_at=func.now(),
            )
        )
        result = await self._session.execute(stmt)
        return result.rowcount or 0
