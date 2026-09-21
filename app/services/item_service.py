"""ItemService (Items/Batches/Combos round).

Store-scoped CRUD, same shape and tier as ProductService/CategoryService.
Items are internal-only: no price-to-customer, no discount capability. Stock
mutation is delegated to `ItemInventoryService`, mirroring how `ProductService`
never touches `stock_quantity` itself.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import (
    ConflictException,
    ItemNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.item import Item
from app.repositories.audit_repository import AuditRepository
from app.repositories.item_repository import ItemRepository
from app.schemas.item import ItemCreateRequest, ItemUpdateRequest

_DUPLICATE_SKU = "An item with this SKU already exists in your store"


class ItemService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._items = ItemRepository(session)
        self._audit = AuditRepository(session)

    async def create(
        self,
        auth: AuthContext,
        payload: ItemCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Item:
        store_id = auth.require_store_id()
        if payload.sku and await self._items.sku_exists_in_store(
            store_id, payload.sku
        ):
            raise ConflictException(_DUPLICATE_SKU, error_code="DUPLICATE_ITEM_SKU")

        item = Item(
            store_id=store_id,
            name=payload.name,
            description=payload.description,
            sku=payload.sku,
            unit_quantity=payload.unit_quantity,
            unit_name=payload.unit_name,
            cost_price=payload.cost_price,
            currency=payload.currency,
            is_active=payload.is_active,
            low_stock_threshold=payload.low_stock_threshold,
            track_inventory=payload.track_inventory,
        )
        try:
            await self._items.add_and_flush(item)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                _DUPLICATE_SKU, error_code="DUPLICATE_ITEM_SKU"
            ) from exc

        await self._audit.record(
            action=AuditAction.ITEM_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="item",
            entity_id=item.id,
            metadata={"name": item.name},
            ip_address=ip_address,
        )
        await self._session.commit()
        return item

    async def update(
        self,
        auth: AuthContext,
        item_id: uuid.UUID,
        payload: ItemUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Item:
        store_id = auth.require_store_id()
        item = await self._get_owned(item_id, store_id)

        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")
        new_sku = values.get("sku")
        if new_sku and await self._items.sku_exists_in_store(
            store_id, new_sku, exclude_id=item_id
        ):
            raise ConflictException(_DUPLICATE_SKU, error_code="DUPLICATE_ITEM_SKU")

        await self._items.update_fields(item, values)
        await self._audit.record(
            action=AuditAction.ITEM_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="item",
            entity_id=item.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return item

    async def soft_delete(
        self,
        auth: AuthContext,
        item_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        store_id = auth.require_store_id()
        await self._get_owned(item_id, store_id)
        rowcount = await self._items.soft_delete(item_id, store_id)
        if rowcount == 0:  # pragma: no cover - defensive
            raise ItemNotFoundException()
        await self._audit.record(
            action=AuditAction.ITEM_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="item",
            entity_id=item_id,
            metadata={"soft_delete": True},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, item_id: uuid.UUID) -> Item:
        return await self._get_owned(item_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> tuple[Sequence[Item], int]:
        store_id = auth.require_store_id()
        rows = await self._items.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
        )
        total = await self._items.count_for_store(
            store_id, include_inactive=include_inactive, search=search
        )
        return rows, total

    # --- internals --------------------------------------------------------

    async def _get_owned(self, item_id: uuid.UUID, store_id: uuid.UUID) -> Item:
        item = await self._items.get_for_store(item_id, store_id)
        if item is None:
            raise ItemNotFoundException()
        return item

    async def ensure_owned(self, store_id: uuid.UUID, item_id: uuid.UUID) -> Item:
        """Used by BatchService when a recipe line names an item — an item
        from another store (or a deleted one) is a 404, never silently
        accepted."""
        item = await self._items.get_for_store(item_id, store_id)
        if item is None:
            raise ItemNotFoundException()
        return item
