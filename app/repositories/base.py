"""Generic repository base (Section 22).

Repositories are the ONLY place SQLAlchemy queries are constructed (Section 1.3/1.4).
They never make authorization decisions and never commit: the service layer owns
the transaction boundary (Section 32). Tenant-scoped subclasses require an
explicit `store_id` so they cannot be called tenant-blind (Section 3).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """CRUD primitives shared by every repository."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # --- read ---------------------------------------------------------------

    async def get(self, entity_id: uuid.UUID) -> ModelT | None:
        """Fetch by primary key.

        NOTE: for tenant-owned entities use the tenant-scoped `get_for_store`
        on the subclass instead — a bare PK lookup is not a tenancy check.
        """
        return await self._session.get(self.model, entity_id)

    async def list_all(self, *, limit: int = 50, offset: int = 0) -> Sequence[ModelT]:
        stmt = select(self.model).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def exists(self, entity_id: uuid.UUID) -> bool:
        stmt = select(func.count()).select_from(self.model).where(
            self.model.id == entity_id
        )
        return bool(await self._session.scalar(stmt))

    # --- write --------------------------------------------------------------

    def add(self, entity: ModelT) -> ModelT:
        """Stage an insert. The service commits."""
        self._session.add(entity)
        return entity

    async def add_and_flush(self, entity: ModelT) -> ModelT:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def flush(self) -> None:
        await self._session.flush()

    async def update_fields(
        self, entity: ModelT, values: dict[str, Any]
    ) -> ModelT:
        """Apply a validated field map. Services decide what is allowed.

        `updated_at` is server-computed (`onupdate=func.now()`): the flush
        below expires it client-side without repopulating it, so a caller that
        serializes `entity` right after (e.g. a Pydantic `from_attributes`
        response model) would trigger an out-of-context lazy load. Refresh it
        explicitly so the entity is safe to read synchronously afterwards.
        """
        for field, value in values.items():
            setattr(entity, field, value)
        await self._session.flush()
        await self._session.refresh(entity, ["updated_at"])
        return entity

    async def hard_delete(self, entity_id: uuid.UUID) -> int:
        """Physical delete. Reserved for platform-level maintenance only
        (Section 1.13 forbids it in normal app flows) and for test fixtures."""
        result = await self._session.execute(
            delete(self.model).where(self.model.id == entity_id)
        )
        return result.rowcount or 0

    # --- helpers for subclasses --------------------------------------------

    async def _first(self, stmt: Select) -> Any:
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def _all(self, stmt: Select) -> Sequence[Any]:
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def _count(self, stmt: Select) -> int:
        return int(await self._session.scalar(stmt) or 0)


class TenantRepository(BaseRepository[ModelT]):
    """Base for store-owned entities (Section 3).

    Every read/write takes `store_id` explicitly and filters on it, so a store
    user changing an ID in an HTTP request sees nothing.
    """

    async def get_for_store(
        self, entity_id: uuid.UUID, store_id: uuid.UUID
    ) -> ModelT | None:
        stmt = select(self.model).where(
            self.model.id == entity_id,
            self.model.store_id == store_id,
        )
        return await self._first(stmt)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[ModelT]:
        stmt = (
            select(self.model)
            .where(self.model.store_id == store_id)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store(self, store_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(self.model)
            .where(self.model.store_id == store_id)
        )
        return await self._count(stmt)

    async def update_for_store(
        self, entity_id: uuid.UUID, store_id: uuid.UUID, values: dict[str, Any]
    ) -> int:
        """Tenant-scoped bulk update; rowcount 0 means "not yours / not found"."""
        if not values:
            return 0
        stmt = (
            update(self.model)
            .where(self.model.id == entity_id, self.model.store_id == store_id)
            .values(**values)
        )
        result = await self._session.execute(stmt)
        return result.rowcount or 0
