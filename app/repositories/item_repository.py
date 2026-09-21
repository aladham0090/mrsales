"""Item data access (Items/Batches/Combos round).

Store-scoped, same shape as ProductRepository: soft-delete only, `sku`
uniqueness checked per store, name search for the owner's catalog screen.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import Select, func, select

from app.models.item import Item
from app.repositories.base import TenantRepository


class ItemRepository(TenantRepository[Item]):
    model = Item

    async def get_for_store(
        self,
        item_id: uuid.UUID,
        store_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Item | None:
        stmt = select(Item).where(Item.id == item_id, Item.store_id == store_id)
        if not include_deleted:
            stmt = stmt.where(Item.deleted_at.is_(None))
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> Sequence[Item]:
        stmt = select(Item).where(
            Item.store_id == store_id, Item.deleted_at.is_(None)
        )
        if not include_inactive:
            stmt = stmt.where(Item.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        stmt = stmt.order_by(Item.name.asc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(Item)
            .where(Item.store_id == store_id, Item.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Item.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        return await self._count(stmt)

    async def sku_exists_in_store(
        self,
        store_id: uuid.UUID,
        sku: str,
        *,
        exclude_id: uuid.UUID | None = None,
    ) -> bool:
        stmt = (
            select(func.count())
            .select_from(Item)
            .where(
                Item.store_id == store_id,
                func.lower(Item.sku) == sku.strip().lower(),
                Item.deleted_at.is_(None),
            )
        )
        if exclude_id is not None:
            stmt = stmt.where(Item.id != exclude_id)
        return bool(await self._count(stmt))

    async def soft_delete(self, item_id: uuid.UUID, store_id: uuid.UUID) -> int:
        return await self.update_for_store(
            item_id,
            store_id,
            {"deleted_at": datetime.now(timezone.utc), "is_active": False},
        )

    @staticmethod
    def _apply_search(stmt: Select, search: str | None) -> Select:
        if not search:
            return stmt
        pattern = f"%{search.strip().lower()}%"
        return stmt.where(func.lower(Item.name).like(pattern))
