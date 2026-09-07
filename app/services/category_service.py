"""CategoryService (V1.0.0.7).

Store-scoped CRUD, same shape and tier as SupplierService: a category is
store configuration, writes sit at `product:write`, and removal is a
soft-delete so a product's `category_id` and order history keep resolving.
Tenant scope always comes from the `AuthContext`, never a request body.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import (
    CategoryNotFoundException,
    ConflictException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.category import Category
from app.repositories.audit_repository import AuditRepository
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreateRequest, CategoryUpdateRequest

_DUPLICATE_NAME = "A category with this name already exists in your store"


class CategoryService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._categories = CategoryRepository(session)
        self._audit = AuditRepository(session)

    async def create(
        self,
        auth: AuthContext,
        payload: CategoryCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Category:
        store_id = auth.require_store_id()
        if await self._categories.name_exists_in_store(store_id, payload.name):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_CATEGORY")
        category = Category(
            store_id=store_id,
            name=payload.name,
            sort_order=payload.sort_order,
            is_active=payload.is_active,
        )
        try:
            await self._categories.add_and_flush(category)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                _DUPLICATE_NAME, error_code="DUPLICATE_CATEGORY"
            ) from exc
        await self._audit.record(
            action=AuditAction.CATEGORY_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="category",
            entity_id=category.id,
            metadata={"name": category.name},
            ip_address=ip_address,
        )
        await self._session.commit()
        return category

    async def update(
        self,
        auth: AuthContext,
        category_id: uuid.UUID,
        payload: CategoryUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Category:
        store_id = auth.require_store_id()
        category = await self._get_owned(category_id, store_id)

        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException(
                "No fields to update", error_code="EMPTY_UPDATE"
            )
        new_name = values.get("name")
        if new_name and await self._categories.name_exists_in_store(
            store_id, new_name, exclude_id=category_id
        ):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_CATEGORY")

        await self._categories.update_fields(category, values)
        await self._audit.record(
            action=AuditAction.CATEGORY_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="category",
            entity_id=category.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return category

    async def soft_delete(
        self,
        auth: AuthContext,
        category_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        """Soft-delete: the row survives and every product that referenced
        it has its `category_id` set to NULL (never cascaded away)."""
        store_id = auth.require_store_id()
        await self._get_owned(category_id, store_id)
        rowcount = await self._categories.soft_delete(category_id, store_id)
        if rowcount == 0:  # pragma: no cover - defensive
            raise CategoryNotFoundException()
        await self._audit.record(
            action=AuditAction.CATEGORY_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="category",
            entity_id=category_id,
            metadata={"soft_delete": True},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, category_id: uuid.UUID) -> Category:
        return await self._get_owned(category_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 100,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> tuple[Sequence[Category], int]:
        store_id = auth.require_store_id()
        rows = await self._categories.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
        )
        total = await self._categories.count_for_store(
            store_id, include_inactive=include_inactive, search=search
        )
        return rows, total

    # --- internals --------------------------------------------------------

    async def _get_owned(
        self, category_id: uuid.UUID, store_id: uuid.UUID
    ) -> Category:
        category = await self._categories.get_for_store(category_id, store_id)
        if category is None:
            # 404, not 403: a cross-store id must not be confirmed to exist.
            raise CategoryNotFoundException()
        return category

    async def ensure_owned(
        self, store_id: uuid.UUID, category_id: uuid.UUID
    ) -> None:
        """Used by ProductService when a product create/update names a
        category — a category from another store (or a deleted one) is a
        404, never silently accepted."""
        if await self._categories.get_for_store(category_id, store_id) is None:
            raise CategoryNotFoundException()
