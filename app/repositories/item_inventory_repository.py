"""Item stock data access. Exact mirror of `inventory_repository.py`, scoped
to `items`/`item_stock_movements` instead of `products`/`stock_movements`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, update

from app.core.enums import StockMovementReason
from app.models.item import Item
from app.models.item_stock_movement import ItemStockMovement
from app.repositories.base import BaseRepository, TenantRepository


class ItemStockRepository(TenantRepository[Item]):
    model = Item

    async def decrement(
        self, item_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Atomically claim `quantity` units. False means insufficient stock.

        An item with `track_inventory=False` always succeeds and its counter
        is left untouched, same escape hatch as `StockRepository.decrement`.
        """
        stmt = (
            update(Item)
            .where(
                Item.id == item_id,
                Item.store_id == store_id,
                Item.deleted_at.is_(None),
                Item.track_inventory.is_(True),
                Item.stock_quantity >= quantity,
            )
            .values(stock_quantity=Item.stock_quantity - quantity)
        )
        result = await self._session.execute(stmt)
        if (result.rowcount or 0) == 1:
            return True
        return await self._is_untracked(item_id, store_id)

    async def increment(
        self, item_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        stmt = (
            update(Item)
            .where(
                Item.id == item_id,
                Item.store_id == store_id,
                Item.deleted_at.is_(None),
                Item.track_inventory.is_(True),
            )
            .values(stock_quantity=Item.stock_quantity + quantity)
        )
        result = await self._session.execute(stmt)
        if (result.rowcount or 0) == 1:
            return True
        return await self._is_untracked(item_id, store_id)

    async def set_quantity(
        self, item_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        stmt = (
            update(Item)
            .where(
                Item.id == item_id,
                Item.store_id == store_id,
                Item.deleted_at.is_(None),
            )
            .values(stock_quantity=quantity)
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1

    async def current_quantity(
        self, item_id: uuid.UUID, store_id: uuid.UUID
    ) -> Decimal | None:
        stmt = select(Item.stock_quantity).where(
            Item.id == item_id, Item.store_id == store_id
        )
        return await self._session.scalar(stmt)

    async def _is_untracked(self, item_id: uuid.UUID, store_id: uuid.UUID) -> bool:
        stmt = select(Item.track_inventory).where(
            Item.id == item_id,
            Item.store_id == store_id,
            Item.deleted_at.is_(None),
        )
        tracked = await self._session.scalar(stmt)
        return tracked is False


class ItemStockMovementRepository(BaseRepository[ItemStockMovement]):
    model = ItemStockMovement

    def record(
        self,
        *,
        store_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity_delta: Decimal,
        reason: StockMovementReason,
        resulting_quantity: Decimal,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
        created_by_user_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> ItemStockMovement:
        movement = ItemStockMovement(
            store_id=store_id,
            item_id=item_id,
            quantity_delta=quantity_delta,
            reason=reason,
            resulting_quantity=resulting_quantity,
            reference_type=reference_type,
            reference_id=reference_id,
            created_by_user_id=created_by_user_id,
            notes=notes,
        )
        self._session.add(movement)
        return movement

    async def list_for_item(
        self,
        store_id: uuid.UUID,
        item_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[ItemStockMovement]:
        stmt = select(ItemStockMovement).where(
            ItemStockMovement.store_id == store_id,
            ItemStockMovement.item_id == item_id,
        )
        stmt = self._apply_window(stmt, start, end)
        stmt = (
            stmt.order_by(ItemStockMovement.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        item_id: uuid.UUID | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(ItemStockMovement)
            .where(ItemStockMovement.store_id == store_id)
        )
        if item_id is not None:
            stmt = stmt.where(ItemStockMovement.item_id == item_id)
        stmt = self._apply_window(stmt, start, end)
        return await self._count(stmt)

    @staticmethod
    def _apply_window(stmt, start: datetime | None, end: datetime | None):
        if start is not None:
            stmt = stmt.where(ItemStockMovement.created_at >= start)
        if end is not None:
            stmt = stmt.where(ItemStockMovement.created_at < end)
        return stmt
