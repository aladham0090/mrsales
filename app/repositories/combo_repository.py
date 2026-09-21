"""Combo + ComboItem data access (Items/Batches/Combos round).

Store-scoped, same "replace the whole set" shape as `BatchRepository`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models.combo import Combo, ComboItem
from app.repositories.base import TenantRepository


class ComboRepository(TenantRepository[Combo]):
    model = Combo

    async def list_active_public(self, store_id: uuid.UUID) -> Sequence[Combo]:
        """Combos a customer/agent may be told about: active, not deleted.
        Same trust boundary as `DiscountRepository.list_active_public` — the
        caller only ever reaches a `store_id` through a public tool that
        already filtered to active stores (search_products/list_stores), so
        no redundant Store join is needed here."""
        stmt = (
            select(Combo)
            .options(selectinload(Combo.items))
            .where(
                Combo.store_id == store_id,
                Combo.is_active.is_(True),
                Combo.deleted_at.is_(None),
            )
            .order_by(Combo.name.asc())
        )
        return await self._all(stmt)

    async def get_for_store(
        self,
        combo_id: uuid.UUID,
        store_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Combo | None:
        stmt = (
            select(Combo)
            .options(selectinload(Combo.items))
            .where(Combo.id == combo_id, Combo.store_id == store_id)
        )
        if not include_deleted:
            stmt = stmt.where(Combo.deleted_at.is_(None))
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> Sequence[Combo]:
        stmt = (
            select(Combo)
            .options(selectinload(Combo.items))
            .where(Combo.store_id == store_id, Combo.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Combo.is_active.is_(True))
        if search:
            pattern = f"%{search.strip().lower()}%"
            stmt = stmt.where(func.lower(Combo.name).like(pattern))
        stmt = stmt.order_by(Combo.name.asc()).limit(limit).offset(offset)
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
            .select_from(Combo)
            .where(Combo.store_id == store_id, Combo.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Combo.is_active.is_(True))
        if search:
            pattern = f"%{search.strip().lower()}%"
            stmt = stmt.where(func.lower(Combo.name).like(pattern))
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
            .select_from(Combo)
            .where(
                Combo.store_id == store_id,
                func.lower(Combo.name) == name.strip().lower(),
                Combo.deleted_at.is_(None),
            )
        )
        if exclude_id is not None:
            stmt = stmt.where(Combo.id != exclude_id)
        return bool(await self._count(stmt))

    async def replace_components(
        self, combo_id: uuid.UUID, lines: Sequence[tuple[uuid.UUID, Decimal]]
    ) -> None:
        await self._session.execute(
            delete(ComboItem).where(ComboItem.combo_id == combo_id)
        )
        for product_id, quantity in lines:
            self._session.add(
                ComboItem(combo_id=combo_id, product_id=product_id, quantity=quantity)
            )
        await self._session.flush()

    async def soft_delete(self, combo_id: uuid.UUID, store_id: uuid.UUID) -> int:
        return await self.update_for_store(
            combo_id,
            store_id,
            {"deleted_at": datetime.now(timezone.utc), "is_active": False},
        )
