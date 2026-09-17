"""Store and store-user data access — Sections 7, 8.

The store *is* the tenant, so `StoreRepository` is not a `TenantRepository`:
its identity argument is the tenant. Everything hanging off the store lives in
its own tenant-scoped repository.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.enums import Role, StoreStatus
from app.models.store import Store
from app.models.store_user import StoreUser
from app.repositories.base import BaseRepository


class StoreRepository(BaseRepository[Store]):
    model = Store

    async def get_active(self, store_id: uuid.UUID) -> Store | None:
        stmt = select(Store).where(
            Store.id == store_id,
            Store.is_active.is_(True),
            Store.status == StoreStatus.ACTIVE,
        )
        return await self._first(stmt)

    async def list_owned_by_user(self, user_id: uuid.UUID) -> Sequence[Store]:
        stmt = select(Store).where(Store.owner_user_id == user_id)
        return await self._all(stmt)

    async def list_public(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        business_category: str | None = None,
    ) -> Sequence[Store]:
        """Stores visible to customers/AI: active only (Section 48).

        `business_category` is matched case-insensitively so the agent's
        SQL filter cannot be defeated by a store owner's own capitalisation
        (free text, not an enum — see `Store.business_category`). This is
        the "search by category in SQL, not by scanning every store" tool
        the agent uses to keep large catalogues cheap in tokens.
        """
        stmt = (
            select(Store)
            .where(Store.is_active.is_(True), Store.status == StoreStatus.ACTIVE)
            .order_by(Store.name)
            .limit(limit)
            .offset(offset)
        )
        if business_category:
            stmt = stmt.where(
                func.lower(Store.business_category) == business_category.lower()
            )
        return await self._all(stmt)


class StoreUserRepository(BaseRepository[StoreUser]):
    model = StoreUser

    async def get_active_memberships(self, user_id: uuid.UUID) -> Sequence[StoreUser]:
        """All active store memberships for a user, store eagerly loaded."""
        stmt = (
            select(StoreUser)
            .where(StoreUser.user_id == user_id, StoreUser.is_active.is_(True))
            .options(selectinload(StoreUser.store))
            .order_by(StoreUser.created_at)
        )
        return await self._all(stmt)

    async def get_membership(
        self, user_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreUser | None:
        stmt = (
            select(StoreUser)
            .where(
                StoreUser.user_id == user_id,
                StoreUser.store_id == store_id,
                StoreUser.is_active.is_(True),
            )
            .options(selectinload(StoreUser.store))
        )
        return await self._first(stmt)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[StoreUser]:
        stmt = (
            select(StoreUser)
            .where(StoreUser.store_id == store_id)
            .options(selectinload(StoreUser.user))
            .order_by(StoreUser.created_at)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def get_for_store(
        self, store_user_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreUser | None:
        stmt = (
            select(StoreUser)
            .where(StoreUser.id == store_user_id, StoreUser.store_id == store_id)
            .options(selectinload(StoreUser.user))
        )
        return await self._first(stmt)

    async def count_owners(self, store_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(StoreUser)
            .where(
                StoreUser.store_id == store_id,
                StoreUser.role == Role.STORE_OWNER,
                StoreUser.is_active.is_(True),
            )
        )
        return await self._count(stmt)
