"""Batch + BatchItem + BatchProduction data access (Items/Batches/Combos round).

Store-scoped, same shape as CampaignRepository: a recipe (`BatchItem` rows)
is replaced wholesale rather than patched line-by-line.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models.batch import Batch, BatchItem, BatchProduction
from app.repositories.base import BaseRepository, TenantRepository


class BatchRepository(TenantRepository[Batch]):
    model = Batch

    async def get_for_store(
        self,
        batch_id: uuid.UUID,
        store_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Batch | None:
        stmt = (
            select(Batch)
            .options(selectinload(Batch.recipe_lines))
            .where(Batch.id == batch_id, Batch.store_id == store_id)
        )
        if not include_deleted:
            stmt = stmt.where(Batch.deleted_at.is_(None))
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> Sequence[Batch]:
        stmt = (
            select(Batch)
            .options(selectinload(Batch.recipe_lines))
            .where(Batch.store_id == store_id, Batch.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Batch.is_active.is_(True))
        if search:
            pattern = f"%{search.strip().lower()}%"
            stmt = stmt.where(func.lower(Batch.name).like(pattern))
        stmt = stmt.order_by(Batch.name.asc()).limit(limit).offset(offset)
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
            .select_from(Batch)
            .where(Batch.store_id == store_id, Batch.deleted_at.is_(None))
        )
        if not include_inactive:
            stmt = stmt.where(Batch.is_active.is_(True))
        if search:
            pattern = f"%{search.strip().lower()}%"
            stmt = stmt.where(func.lower(Batch.name).like(pattern))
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
            .select_from(Batch)
            .where(
                Batch.store_id == store_id,
                func.lower(Batch.name) == name.strip().lower(),
                Batch.deleted_at.is_(None),
            )
        )
        if exclude_id is not None:
            stmt = stmt.where(Batch.id != exclude_id)
        return bool(await self._count(stmt))

    async def replace_recipe(
        self, batch_id: uuid.UUID, lines: Sequence[tuple[uuid.UUID, Decimal]]
    ) -> None:
        """Delete every existing recipe line and insert the given set, inside
        the caller's transaction — same "replace the whole set" shape as
        `CampaignRepository.replace_products`."""
        await self._session.execute(
            delete(BatchItem).where(BatchItem.batch_id == batch_id)
        )
        for item_id, quantity_required in lines:
            self._session.add(
                BatchItem(
                    batch_id=batch_id,
                    item_id=item_id,
                    quantity_required=quantity_required,
                )
            )
        await self._session.flush()

    async def soft_delete(self, batch_id: uuid.UUID, store_id: uuid.UUID) -> int:
        return await self.update_for_store(
            batch_id,
            store_id,
            {"deleted_at": datetime.now(timezone.utc), "is_active": False},
        )


class BatchProductionRepository(BaseRepository[BatchProduction]):
    model = BatchProduction

    async def list_for_batch(
        self,
        store_id: uuid.UUID,
        batch_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[BatchProduction]:
        stmt = (
            select(BatchProduction)
            .where(
                BatchProduction.store_id == store_id,
                BatchProduction.batch_id == batch_id,
            )
            .order_by(BatchProduction.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)
