"""BatchService (Items/Batches/Combos round).

`create`/`update` manage the recipe header + lines, verifying every recipe
item and the output product belong to the calling store (same discipline as
`CampaignService._resolve_owned_products`).

`produce()` is the actual manufacturing workflow: for `runs` production runs,
atomically consume `runs * quantity_required` from every recipe item's stock
and credit `runs * output_quantity` onto the output product's stock, all in
one transaction — a failure anywhere (e.g. one item is short) rolls back the
whole run, so a batch can never partially consume its recipe.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, StockMovementReason
from app.core.exceptions import (
    BatchNotFoundException,
    ConflictException,
    ProductNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.batch import Batch, BatchProduction
from app.repositories.audit_repository import AuditRepository
from app.repositories.batch_repository import BatchProductionRepository, BatchRepository
from app.repositories.inventory_repository import StockMovementRepository, StockRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.batch import BatchCreateRequest, BatchUpdateRequest
from app.services.item_inventory_service import ItemInventoryService, ItemStockLine
from app.services.item_service import ItemService

_DUPLICATE_NAME = "A batch with this name already exists in your store"


class BatchService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._batches = BatchRepository(session)
        self._productions = BatchProductionRepository(session)
        self._products = ProductRepository(session)
        self._items_service = ItemService(session)
        self._item_inventory = ItemInventoryService(session)
        self._product_stock = StockRepository(session)
        self._product_movements = StockMovementRepository(session)
        self._audit = AuditRepository(session)

    # --- recipe header + lines ---------------------------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: BatchCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Batch:
        store_id = auth.require_store_id()
        if await self._batches.name_exists_in_store(store_id, payload.name):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_BATCH")

        output_product = await self._resolve_owned_product(
            store_id, payload.output_product_id
        )
        recipe_lines = await self._resolve_recipe(store_id, payload.recipe)

        batch = Batch(
            store_id=store_id,
            name=payload.name,
            output_product_id=output_product.id,
            output_quantity=payload.output_quantity,
            is_active=payload.is_active,
        )
        try:
            await self._batches.add_and_flush(batch)
            await self._batches.replace_recipe(batch.id, recipe_lines)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                _DUPLICATE_NAME, error_code="DUPLICATE_BATCH"
            ) from exc

        await self._audit.record(
            action=AuditAction.BATCH_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="batch",
            entity_id=batch.id,
            metadata={"name": batch.name, "recipe_lines": len(recipe_lines)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(batch.id, store_id)

    async def update(
        self,
        auth: AuthContext,
        batch_id: uuid.UUID,
        payload: BatchUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Batch:
        store_id = auth.require_store_id()
        batch = await self._get_owned(batch_id, store_id)

        values = payload.model_dump(exclude_unset=True, exclude={"recipe"})
        if payload.recipe is None and not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")

        new_name = values.get("name")
        if new_name and await self._batches.name_exists_in_store(
            store_id, new_name, exclude_id=batch_id
        ):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_BATCH")

        new_output_product_id = values.get("output_product_id")
        if new_output_product_id is not None:
            await self._resolve_owned_product(store_id, new_output_product_id)

        if values:
            await self._batches.update_fields(batch, values)

        recipe_size = len(batch.recipe_lines)
        if payload.recipe is not None:
            recipe_lines = await self._resolve_recipe(store_id, payload.recipe)
            await self._batches.replace_recipe(batch.id, recipe_lines)
            recipe_size = len(recipe_lines)

        await self._audit.record(
            action=AuditAction.BATCH_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="batch",
            entity_id=batch.id,
            metadata={"fields": sorted(values.keys()), "recipe_lines": recipe_size},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(batch.id, store_id)

    async def soft_delete(
        self,
        auth: AuthContext,
        batch_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        store_id = auth.require_store_id()
        await self._get_owned(batch_id, store_id)
        rowcount = await self._batches.soft_delete(batch_id, store_id)
        if rowcount == 0:  # pragma: no cover - defensive
            raise BatchNotFoundException()
        await self._audit.record(
            action=AuditAction.BATCH_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="batch",
            entity_id=batch_id,
            metadata={"soft_delete": True},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, batch_id: uuid.UUID) -> Batch:
        return await self._get_owned(batch_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> tuple[Sequence[Batch], int]:
        store_id = auth.require_store_id()
        rows = await self._batches.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
        )
        total = await self._batches.count_for_store(
            store_id, include_inactive=include_inactive, search=search
        )
        return rows, total

    # --- the manufacturing workflow -----------------------------------------

    async def produce(
        self,
        auth: AuthContext,
        batch_id: uuid.UUID,
        runs: int,
        *,
        ip_address: str | None = None,
    ) -> BatchProduction:
        """Run this batch's recipe `runs` times.

        Consumes item stock first (raises + rolls back the whole transaction
        if any recipe item is short), then credits the output product —
        never the other way around, so a short recipe never leaves the
        product over-credited even transiently within the transaction.
        """
        store_id = auth.require_store_id()
        batch = await self._get_owned(batch_id, store_id)
        if not batch.is_active:
            raise ValidationException(
                "An inactive batch cannot be produced",
                error_code="BATCH_INACTIVE",
            )
        if not batch.recipe_lines:
            raise ValidationException(
                "This batch has no recipe lines to produce",
                error_code="BATCH_EMPTY_RECIPE",
            )

        lines = [
            ItemStockLine(item_id=line.item_id, quantity=line.quantity_required * runs)
            for line in batch.recipe_lines
        ]

        production = BatchProduction(
            store_id=store_id,
            batch_id=batch.id,
            runs=runs,
            output_quantity_produced=batch.output_quantity * runs,
            created_by_user_id=auth.user_id,
        )
        self._productions.add(production)
        await self._session.flush()

        await self._item_inventory.decrement_for_production(
            store_id=store_id,
            lines=lines,
            batch_production_id=production.id,
            actor_user_id=auth.user_id,
        )

        await self._product_stock.increment(
            batch.output_product_id, store_id, production.output_quantity_produced
        )
        product_resulting = await self._product_stock.current_quantity(
            batch.output_product_id, store_id
        )
        self._product_movements.record(
            store_id=store_id,
            product_id=batch.output_product_id,
            quantity_delta=production.output_quantity_produced,
            reason=StockMovementReason.MANUAL_ADJUSTMENT,
            resulting_quantity=product_resulting,
            reference_type="batch_production",
            reference_id=production.id,
            created_by_user_id=auth.user_id,
        )

        await self._audit.record(
            action=AuditAction.BATCH_PRODUCED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="batch",
            entity_id=batch.id,
            metadata={
                "runs": runs,
                "output_product_id": str(batch.output_product_id),
                "output_quantity_produced": str(production.output_quantity_produced),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._session.refresh(production)
        return production

    # --- internals ----------------------------------------------------------

    async def _get_owned(self, batch_id: uuid.UUID, store_id: uuid.UUID) -> Batch:
        batch = await self._batches.get_for_store(batch_id, store_id)
        if batch is None:
            raise BatchNotFoundException()
        return batch

    async def _resolve_owned_product(self, store_id: uuid.UUID, product_id: uuid.UUID):
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException(
                "The output product must be one of your own products",
                error_code="BATCH_OUTPUT_PRODUCT_INVALID",
            )
        return product

    async def _resolve_recipe(
        self, store_id: uuid.UUID, recipe
    ) -> list[tuple[uuid.UUID, Decimal]]:
        seen: set[uuid.UUID] = set()
        lines: list[tuple[uuid.UUID, Decimal]] = []
        for line in recipe:
            if line.item_id in seen:
                raise ValidationException(
                    "The same item appears twice in this recipe; merge the "
                    "quantities",
                    error_code="DUPLICATE_RECIPE_LINE",
                )
            seen.add(line.item_id)
            await self._items_service.ensure_owned(store_id, line.item_id)
            lines.append((line.item_id, line.quantity_required))
        return lines
