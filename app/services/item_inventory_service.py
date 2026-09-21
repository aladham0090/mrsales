"""ItemInventoryService.

The only writer of `items.stock_quantity` outside `BatchService.produce()`
(which consumes item stock as part of a production run). Mirrors
`InventoryService`'s discipline exactly: every mutation pairs an atomic
counter update with an `item_stock_movements` ledger row inside one
transaction.

`decrement_for_production` deliberately does NOT commit: it runs inside
`BatchService.produce()`'s transaction, so a failed production never
partially consumes item stock.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, StockMovementReason
from app.core.exceptions import (
    ItemNotFoundException,
    ItemOutOfStockException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.item import Item
from app.models.item_stock_movement import ItemStockMovement
from app.repositories.audit_repository import AuditRepository
from app.repositories.item_inventory_repository import (
    ItemStockMovementRepository,
    ItemStockRepository,
)
from app.repositories.item_repository import ItemRepository

_ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class ItemStockLine:
    """One item/quantity pair to move. Quantities are always positive."""

    item_id: uuid.UUID
    quantity: Decimal


class ItemInventoryService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._stock = ItemStockRepository(session)
        self._movements = ItemStockMovementRepository(session)
        self._items = ItemRepository(session)
        self._audit = AuditRepository(session)

    # --- batch production (runs inside BatchService's transaction) ---------

    async def decrement_for_production(
        self,
        *,
        store_id: uuid.UUID,
        lines: Sequence[ItemStockLine],
        batch_production_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Claim item stock for a batch production run. Raises if any recipe
        line is short. Same conditional-UPDATE-by-rowcount shape as
        `InventoryService.decrement_for_order` so two concurrent production
        runs cannot both consume the last unit of an item."""
        for line in lines:
            self._assert_positive(line.quantity)
            claimed = await self._stock.decrement(line.item_id, store_id, line.quantity)
            if not claimed:
                raise ItemOutOfStockException(
                    "An item required by this batch is out of stock",
                    details={"item_id": str(line.item_id)},
                )
            await self._record_movement(
                store_id=store_id,
                item_id=line.item_id,
                quantity_delta=-line.quantity,
                reason=StockMovementReason.MANUAL_ADJUSTMENT,
                reference_type="batch_production",
                reference_id=batch_production_id,
                created_by_user_id=actor_user_id,
            )

    # --- manual receipt / correction (owns its own transaction) -----------

    async def receive(
        self,
        auth: AuthContext,
        item_id: uuid.UUID,
        quantity: Decimal,
        *,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> Item:
        """Add received stock (e.g. buying more tomatoes). The Items
        equivalent of `InventoryService.increment_for_receipt`, but not tied
        to a purchase order — Items are a later round for supplier receiving."""
        store_id = auth.require_store_id()
        self._assert_positive(quantity)
        item = await self._items.get_for_store(item_id, store_id)
        if item is None:
            raise ItemNotFoundException()

        await self._stock.increment(item.id, store_id, quantity)
        resulting = Decimal(item.stock_quantity) + quantity
        self._movements.record(
            store_id=store_id,
            item_id=item.id,
            quantity_delta=quantity,
            reason=StockMovementReason.MANUAL_ADJUSTMENT,
            resulting_quantity=resulting,
            reference_type="manual",
            created_by_user_id=auth.user_id,
            notes=notes,
        )
        await self._session.commit()
        await self._session.refresh(item)
        return item

    async def manual_adjustment(
        self,
        auth: AuthContext,
        item_id: uuid.UUID,
        new_quantity: Decimal,
        *,
        reason_note: str | None = None,
        ip_address: str | None = None,
    ) -> Item:
        """Absolute stock correction (stock take, spoilage, shrinkage)."""
        store_id = auth.require_store_id()
        if new_quantity < _ZERO:
            raise ValidationException(
                "Stock quantity cannot be negative", error_code="INVALID_STOCK_QUANTITY"
            )

        item = await self._items.get_for_store(item_id, store_id)
        if item is None:
            raise ItemNotFoundException()

        previous = Decimal(item.stock_quantity)
        delta = new_quantity - previous
        await self._stock.set_quantity(item.id, store_id, new_quantity)
        self._movements.record(
            store_id=store_id,
            item_id=item.id,
            quantity_delta=delta,
            reason=StockMovementReason.MANUAL_ADJUSTMENT,
            resulting_quantity=new_quantity,
            reference_type="manual",
            created_by_user_id=auth.user_id,
            notes=reason_note,
        )
        await self._audit.record(
            action=AuditAction.STOCK_ADJUSTED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="item",
            entity_id=item.id,
            metadata={
                "previous_quantity": str(previous),
                "new_quantity": str(new_quantity),
                "delta": str(delta),
                "note": (reason_note or "")[:500],
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._session.refresh(item)
        return item

    # --- reads --------------------------------------------------------------

    async def list_movements(
        self,
        auth: AuthContext,
        *,
        item_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[Sequence[ItemStockMovement], int]:
        store_id = auth.require_store_id()
        if item_id is not None:
            rows = await self._movements.list_for_item(
                store_id, item_id, limit=limit, offset=offset
            )
        else:
            rows = await self._movements.list_for_store(
                store_id, limit=limit, offset=offset
            )
        total = await self._movements.count_for_store(store_id, item_id=item_id)
        return rows, total

    # --- internals ----------------------------------------------------------

    async def _record_movement(
        self,
        *,
        store_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity_delta: Decimal,
        reason: StockMovementReason,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
        created_by_user_id: uuid.UUID | None = None,
    ) -> None:
        resulting = await self._stock.current_quantity(item_id, store_id)
        if resulting is None:  # pragma: no cover - defensive
            raise ItemNotFoundException()
        self._movements.record(
            store_id=store_id,
            item_id=item_id,
            quantity_delta=quantity_delta,
            reason=reason,
            resulting_quantity=resulting,
            reference_type=reference_type,
            reference_id=reference_id,
            created_by_user_id=created_by_user_id,
        )

    @staticmethod
    def _assert_positive(quantity: Decimal) -> None:
        if quantity <= _ZERO:
            raise ValidationException(
                "Quantity must be positive", error_code="INVALID_QUANTITY"
            )
