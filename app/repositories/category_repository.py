"""Category data access (V1.0.0.7).

Store-scoped, same shape as SupplierRepository. Soft-delete only: a
category's row survives so products that referenced it (now `category_id`
NULL) and any order history keep resolving.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import Select, func, select, update

from app.models.category import Category
from app.models.product import Product
from app.repositories.base import TenantRepository


class CategoryRepository(TenantRepository[Category]):
    model = Category

    async def get_for_store(
        self,
        category_id: uuid.UUID,
        store_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Category | None:
        stmt = select(Category).where(
            Category.id == category_id, Category.store_id == store_id
        )
        if not include_deleted:
            stmt = stmt.where(Category.deleted_at.is_(None))
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> Sequence[Category]:
        stmt = select(Category).where(
            Category.store_id == store_id, Category.deleted_at.is_(None)
        )
        if not include_inactive:
            stmt = stmt.where(Category.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        stmt = (
            stmt.order_by(Category.sort_order.asc(), Category.name.asc())
            .limit(limit)
            .offset(offset)
        )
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
            .select_from(Category)
            .where(Category.store_id == store_id, Category.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Category.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        return await self._count(stmt)

    async def name_exists_in_store(
        self,
        store_id: uuid.UUID,
        name: str,
        *,
        exclude_id: uuid.UUID | None = None,
    ) -> bool:
        stmt = (
            select(func.count())
            .select_from(Category)
            .where(
                Category.store_id == store_id,
                func.lower(Category.name) == name.strip().lower(),
                Category.deleted_at.is_(None),
            )
        )
        if exclude_id is not None:
            stmt = stmt.where(Category.id != exclude_id)
        return bool(await self._count(stmt))

    async def soft_delete(
        self, category_id: uuid.UUID, store_id: uuid.UUID
    ) -> int:
        """Soft-delete the category AND null out `category_id` on every
        product that pointed at it, so the catalog stays consistent without
        a DB-level cascade doing it silently."""
        await self._session.execute(
            update(Product)
            .where(Product.store_id == store_id, Product.category_id == category_id)
            .values(category_id=None)
        )
        return await self.update_for_store(
            category_id,
            store_id,
            {"deleted_at": datetime.now(timezone.utc), "is_active": False},
        )

    @staticmethod
    def _apply_search(stmt: Select, search: str | None) -> Select:
        if not search:
            return stmt
        pattern = f"%{search.strip().lower()}%"
        return stmt.where(func.lower(Category.name).like(pattern))
