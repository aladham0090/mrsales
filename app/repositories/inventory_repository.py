"""Stock data access.

The decrement is a single conditional UPDATE checked by rowcount, never a
read-check-write — the same shape as `DiscountRepository.consume_usage()`, and
for the same reason: two concurrent orders must not both sell the last unit.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, update

from app.core.enums import StockMovementReason
from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.repositories.base import BaseRepository, TenantRepository


class StockRepository(TenantRepository[Product]):
    """Stock mutations on `products`. Tenant-scoped like every product query."""

    model = Product

    async def decrement(
        self, product_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Atomically claim `quantity` units. False means insufficient stock.

        A product with `track_inventory=False` always succeeds and its counter
        is left untouched, so a made-to-order item never goes negative.
        """
        stmt = (
            update(Product)
            .where(
                Product.id == product_id,
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
                Product.stock_quantity >= quantity,
            )
            .values(stock_quantity=Product.stock_quantity - quantity)
        )
        result = await self._session.execute(stmt)
        if (result.rowcount or 0) == 1:
            return True
        # Zero rows means either "not enough stock" or "untracked product",
        # which the UPDATE deliberately skips. Only the latter is a success.
        return await self._is_untracked(product_id, store_id)

    async def increment(
        self, product_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Add stock back (a receipt or a restock). Untracked products no-op."""
        stmt = (
            update(Product)
            .where(
                Product.id == product_id,
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
                Product.track_inventory.is_(True),
            )
            .values(stock_quantity=Product.stock_quantity + quantity)
        )
        result = await self._session.execute(stmt)
        if (result.rowcount or 0) == 1:
            return True
        return await self._is_untracked(product_id, store_id)

    async def set_quantity(
        self, product_id: uuid.UUID, store_id: uuid.UUID, quantity: Decimal
    ) -> bool:
        """Absolute correction (stock take). Guarded against a negative value
        by the caller and by `ck_products_stock_non_negative`."""
        stmt = (
            update(Product)
            .where(
                Product.id == product_id,
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
            )
            .values(stock_quantity=quantity)
        )
        result = await self._session.execute(stmt)
        return (result.rowcount or 0) == 1

    async def current_quantity(
        self, product_id: uuid.UUID, store_id: uuid.UUID
    ) -> Decimal | None:
        stmt = select(Product.stock_quantity).where(
            Product.id == product_id, Product.store_id == store_id
        )
        return await self._session.scalar(stmt)

    async def _is_untracked(
        self, product_id: uuid.UUID, store_id: uuid.UUID
    ) -> bool:
        stmt = select(Product.track_inventory).where(
            Product.id == product_id,
            Product.store_id == store_id,
            Product.deleted_at.is_(None),
        )
        tracked = await self._session.scalar(stmt)
        return tracked is False


class StockMovementRepository(BaseRepository[StockMovement]):
    """The ledger. Append-only: no update or delete method exists here."""

    model = StockMovement

    def record(
        self,
        *,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity_delta: Decimal,
        reason: StockMovementReason,
        resulting_quantity: Decimal,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
        created_by_user_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> StockMovement:
        """Stage a movement inside the caller's transaction."""
        movement = StockMovement(
            store_id=store_id,
            product_id=product_id,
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

    async def list_for_product(
        self,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[StockMovement]:
        stmt = select(StockMovement).where(
            StockMovement.store_id == store_id,
            StockMovement.product_id == product_id,
        )
        stmt = self._apply_window(stmt, start, end)
        stmt = (
            stmt.order_by(StockMovement.created_at.desc()).limit(limit).offset(offset)
        )
        return await self._all(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[StockMovement]:
        stmt = select(StockMovement).where(StockMovement.store_id == store_id)
        stmt = self._apply_window(stmt, start, end)
        stmt = (
            stmt.order_by(StockMovement.created_at.desc()).limit(limit).offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        product_id: uuid.UUID | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> int:
        stmt = select(func.count()).select_from(StockMovement).where(
            StockMovement.store_id == store_id
        )
        if product_id is not None:
            stmt = stmt.where(StockMovement.product_id == product_id)
        stmt = self._apply_window(stmt, start, end)
        return await self._count(stmt)

    @staticmethod
    def _apply_window(stmt, start: datetime | None, end: datetime | None):
        if start is not None:
            stmt = stmt.where(StockMovement.created_at >= start)
        if end is not None:
            stmt = stmt.where(StockMovement.created_at < end)
        return stmt
