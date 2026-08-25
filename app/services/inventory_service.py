"""InventoryService.

The only writer of `products.stock_quantity` outside
`PurchaseOrderService.receive()`. Every mutation pairs an atomic counter update
with a `stock_movements` ledger row inside one transaction, so the counter and
its explanation can never disagree.

`decrement_for_order` / `restock_for_cancellation` deliberately do NOT commit:
they run inside the caller's order transaction, so a rolled-back order never
consumes stock (same discipline as `DiscountService.consume_for_order`).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, StockMovementReason
from app.core.exceptions import (
    ProductNotFoundException,
    ProductOutOfStockException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.product import Product
from app.models.stock_movement import StockMovement
from app.repositories.audit_repository import AuditRepository
from app.repositories.inventory_repository import (
    StockMovementRepository,
    StockRepository,
)
from app.repositories.product_repository import ProductRepository

_ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class StockLine:
    """One product/quantity pair to move. Quantities are always positive."""

    product_id: uuid.UUID
    quantity: Decimal


class InventoryService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._stock = StockRepository(session)
        self._movements = StockMovementRepository(session)
        self._products = ProductRepository(session)
        self._audit = AuditRepository(session)

    # --- order flow (runs inside the caller's transaction) ------------------

    async def decrement_for_order(
        self,
        *,
        store_id: uuid.UUID,
        lines: Sequence[StockLine],
        order_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Claim stock for an order. Raises if any tracked line is short.

        Each line is a single conditional UPDATE checked by rowcount, so two
        concurrent orders cannot both take the last unit; the DB
        `ck_products_stock_non_negative` check is the final line of defense.
        """
        for line in lines:
            self._assert_positive(line.quantity)
            claimed = await self._stock.decrement(
                line.product_id, store_id, line.quantity
            )
            if not claimed:
                raise ProductOutOfStockException(
                    "A product in this order is out of stock",
                    details={"product_id": str(line.product_id)},
                )
            await self._record_movement(
                store_id=store_id,
                product_id=line.product_id,
                quantity_delta=-line.quantity,
                reason=StockMovementReason.ORDER_SOLD,
                reference_type="order",
                reference_id=order_id,
                created_by_user_id=actor_user_id,
            )

    async def restock_for_cancellation(
        self,
        *,
        store_id: uuid.UUID,
        lines: Sequence[StockLine],
        order_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Return stock an order had claimed.

        Deliberately unlike the discount-usage precedent, which is not
        reversed on cancellation: stock is a physical count, so a cancelled
        order must give it back (SUPPLIER_INVENTORY_ARCHITECTURE.md section 7.3).
        """
        for line in lines:
            self._assert_positive(line.quantity)
            await self._stock.increment(line.product_id, store_id, line.quantity)
            await self._record_movement(
                store_id=store_id,
                product_id=line.product_id,
                quantity_delta=line.quantity,
                reason=StockMovementReason.RETURN_RESTOCK,
                reference_type="order",
                reference_id=order_id,
                created_by_user_id=actor_user_id,
            )

    # --- purchase receiving (runs inside PurchaseOrderService's transaction) -

    async def increment_for_receipt(
        self,
        *,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: Decimal,
        purchase_order_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Add received stock. The only path by which stock increases from a PO."""
        self._assert_positive(quantity)
        await self._stock.increment(product_id, store_id, quantity)
        await self._record_movement(
            store_id=store_id,
            product_id=product_id,
            quantity_delta=quantity,
            reason=StockMovementReason.PURCHASE_RECEIVED,
            reference_type="purchase_order",
            reference_id=purchase_order_id,
            created_by_user_id=actor_user_id,
        )

    # --- manual correction (owns its own transaction) -----------------------

    async def manual_adjustment(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        new_quantity: Decimal,
        *,
        reason_note: str | None = None,
        ip_address: str | None = None,
    ) -> Product:
        """Absolute stock correction (stock take, damage, shrinkage)."""
        store_id = auth.require_store_id()
        if new_quantity < _ZERO:
            raise ValidationException(
                "Stock quantity cannot be negative", error_code="INVALID_STOCK_QUANTITY"
            )

        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()

        previous = Decimal(product.stock_quantity)
        delta = new_quantity - previous
        await self._stock.set_quantity(product.id, store_id, new_quantity)
        self._movements.record(
            store_id=store_id,
            product_id=product.id,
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
            entity_type="product",
            entity_id=product.id,
            metadata={
                "previous_quantity": str(previous),
                "new_quantity": str(new_quantity),
                "delta": str(delta),
                "note": (reason_note or "")[:500],
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._session.refresh(product)
        return product

    # --- reads --------------------------------------------------------------

    async def list_movements(
        self,
        auth: AuthContext,
        *,
        product_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[Sequence[StockMovement], int]:
        store_id = auth.require_store_id()
        if product_id is not None:
            rows = await self._movements.list_for_product(
                store_id, product_id, limit=limit, offset=offset
            )
        else:
            rows = await self._movements.list_for_store(
                store_id, limit=limit, offset=offset
            )
        total = await self._movements.count_for_store(store_id, product_id=product_id)
        return rows, total

    # --- internals ----------------------------------------------------------

    async def _record_movement(
        self,
        *,
        store_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity_delta: Decimal,
        reason: StockMovementReason,
        reference_type: str,
        reference_id: uuid.UUID | None,
        created_by_user_id: uuid.UUID | None,
    ) -> None:
        """Ledger row carrying the post-movement quantity, read back from the
        row the atomic UPDATE just wrote so the snapshot is the real value."""
        resulting = await self._stock.current_quantity(product_id, store_id)
        self._movements.record(
            store_id=store_id,
            product_id=product_id,
            quantity_delta=quantity_delta,
            reason=reason,
            resulting_quantity=resulting if resulting is not None else _ZERO,
            reference_type=reference_type,
            reference_id=reference_id,
            created_by_user_id=created_by_user_id,
        )

    @staticmethod
    def _assert_positive(quantity: Decimal) -> None:
        if quantity is None or quantity <= _ZERO:
            raise ValidationException(
                "Stock movement quantity must be greater than zero",
                error_code="INVALID_STOCK_QUANTITY",
            )
