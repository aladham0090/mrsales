"""OrderService — Sections 16, 32, 47, 48.

Order creation is the one place several other services' guarantees are
composed inside a single transaction:

  validate customer -> validate store active -> price the cart (which locks
  and validates products) -> atomically consume discount usage -> insert the
  order + items -> audit -> commit.

Any failure anywhere in that chain rolls the whole thing back, so a failed
order can never have partially consumed a discount or left an orphaned row.

Idempotency (Section 16 / 47): the caller supplies `idempotency_key`; a
pre-check returns an existing order by that key, and a race that slips past
the pre-check is caught by the `(customer_id, idempotency_key)` unique
constraint and resolved by re-reading rather than erroring the client.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, OrderStatus
from app.core.exceptions import (
    ForbiddenException,
    InvalidStateTransitionException,
    OrderNotFoundException,
    OrderNotVoidableException,
)
from app.core.security import AuthContext
from app.models.order import Order
from app.models.order_item import OrderItem
from app.repositories.audit_repository import AuditRepository
from app.repositories.cost_pricing import current_unit_costs
from app.repositories.order_repository import OrderItemRepository, OrderRepository
from app.schemas.order import OrderCreateRequest
from app.services.customer_service import CustomerService
from app.services.discount_service import DiscountService
from app.services.inventory_service import InventoryService, StockLine
from app.services.order_dispatch_service import OrderDispatchService
from app.services.pricing_service import PricingService
from app.services.store_service import StoreService

# Section 10: the only transitions that may ever be persisted.
_ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset(
        {OrderStatus.CONFIRMED, OrderStatus.CANCELLED, OrderStatus.FAILED}
    ),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.PROCESSING, OrderStatus.CANCELLED}),
    OrderStatus.PROCESSING: frozenset(
        {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED}
    ),
    OrderStatus.OUT_FOR_DELIVERY: frozenset({OrderStatus.DELIVERED, OrderStatus.FAILED}),
    OrderStatus.DELIVERED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
    OrderStatus.FAILED: frozenset(),
}
_TERMINAL_STATUSES = frozenset(
    {OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.FAILED}
)
# Statuses a customer may still back out of themselves.
_CUSTOMER_CANCELLABLE = frozenset({OrderStatus.PENDING, OrderStatus.CONFIRMED})
# Entering either of these returns the order's stock (section 7.3): a failed
# order never legitimately held stock either.
_RESTOCKING_STATUSES = frozenset({OrderStatus.CANCELLED, OrderStatus.FAILED})


class OrderService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._orders = OrderRepository(session)
        self._order_items = OrderItemRepository(session)
        self._audit = AuditRepository(session)
        self._pricing = PricingService(session)
        self._discounts = DiscountService(session)
        self._stores = StoreService(session)
        self._customers = CustomerService(session)
        self._inventory = InventoryService(session)
        self._dispatch = OrderDispatchService(session)

    # --- creation (Section 16 / 32 / 47) -------------------------------------

    async def create_order(
        self,
        auth: AuthContext,
        payload: OrderCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Order:
        customer_id = auth.require_customer_id()

        existing = await self._orders.get_by_idempotency_key(
            customer_id, payload.idempotency_key
        )
        if existing is not None:
            return existing

        try:
            return await self._create_order_row(
                auth, customer_id, payload, ip_address=ip_address
            )
        except IntegrityError:
            # Lost the race to a concurrent identical submit. The unique
            # constraint is what actually enforces idempotency; re-read and
            # return the row the other request created, never a 409.
            await self._session.rollback()
            replay = await self._orders.get_by_idempotency_key(
                customer_id, payload.idempotency_key
            )
            if replay is None:  # pragma: no cover - defensive
                raise
            await self._audit.record(
                action=AuditAction.ORDER_IDEMPOTENT_REPLAY,
                actor_user_id=auth.user_id,
                store_id=replay.store_id,
                entity_type="order",
                entity_id=replay.id,
                metadata={"idempotency_key": payload.idempotency_key},
                ip_address=ip_address,
            )
            await self._session.commit()
            return replay

    async def _create_order_row(
        self,
        auth: AuthContext,
        customer_id: uuid.UUID,
        payload: OrderCreateRequest,
        *,
        ip_address: str | None,
    ) -> Order:
        await self._customers.assert_active_customer(auth)
        await self._stores.assert_can_accept_orders(payload.store_id)

        # Prices, validates stock/activity, and locks the priced rows so a
        # concurrent edit can't slip between quoting and inserting.
        quote = await self._pricing.quote_cart(
            store_id=payload.store_id,
            items=payload.items,
            delivery_requested=payload.delivery_requested,
            session_id=payload.session_id,
            lock_products=True,
        )

        # Atomic, conditional claim; raises ProductOutOfStockException on loss.
        await self._inventory.decrement_for_order(
            store_id=payload.store_id,
            lines=[
                StockLine(product_id=line.product_id, quantity=Decimal(line.quantity))
                for line in quote.lines
            ],
        )

        # Atomic, conditional claim; raises DiscountExhaustedException on loss.
        await self._discounts.consume_for_order(
            store_id=payload.store_id, discount_ids=quote.consumed_discount_ids
        )

        # Snapshot each line's current cost so Profit & Loss can compute real
        # COGS later without joining a supplier cost that may since have
        # changed. A product with no supplier link is simply absent — its
        # line keeps cost_price_snapshot NULL, excluded from COGS rather than
        # assumed zero (see OrderItem.cost_price_snapshot).
        costs = await current_unit_costs(
            self._session,
            payload.store_id,
            [line.product_id for line in quote.lines],
        )

        order = Order(
            customer_id=customer_id,
            session_id=payload.session_id,
            store_id=payload.store_id,
            idempotency_key=payload.idempotency_key,
            status=OrderStatus.PENDING,
            subtotal=quote.subtotal,
            discount_total=quote.discount_total,
            delivery_fee=quote.delivery_fee,
            total=quote.total,
            currency=quote.currency,
            shipping_address=payload.shipping_address,
            payment_method=payload.payment_method,
        )
        order.items = [
            OrderItem(
                product_id=line.product_id,
                product_name_snapshot=line.product_name,
                unit_price_snapshot=line.unit_price,
                quantity=line.quantity,
                discount_snapshot=line.discount_amount,
                line_total=line.line_total,
                cost_price_snapshot=costs.get(line.product_id),
            )
            for line in quote.lines
        ]
        self._session.add(order)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.ORDER_CREATED,
            actor_user_id=auth.user_id,
            store_id=payload.store_id,
            entity_type="order",
            entity_id=order.id,
            metadata={
                "total": str(order.total),
                "item_count": len(order.items),
                "idempotency_key": payload.idempotency_key,
            },
            ip_address=ip_address,
        )

        # V1.0.0.5: a delivery order is handed straight to the store's
        # delivery agents as a PENDING dispatch, in this same transaction.
        if payload.delivery_requested:
            await self._dispatch.create_for_order(
                order, actor_user_id=auth.user_id, ip_address=ip_address
            )

        await self._session.commit()
        return order

    # --- reads ----------------------------------------------------------------

    async def get_for_customer(self, auth: AuthContext, order_id: uuid.UUID) -> Order:
        order = await self._orders.get_for_customer(
            order_id, auth.require_customer_id()
        )
        if order is None:
            raise OrderNotFoundException()
        return order

    async def list_for_customer(
        self, auth: AuthContext, *, limit: int = 50, offset: int = 0
    ) -> tuple[Sequence[Order], int]:
        customer_id = auth.require_customer_id()
        rows = await self._orders.list_for_customer(
            customer_id, limit=limit, offset=offset
        )
        total = await self._orders.count_for_customer(customer_id)
        return rows, total

    async def get_for_store(self, auth: AuthContext, order_id: uuid.UUID) -> Order:
        order = await self._orders.get_for_store(order_id, auth.require_store_id())
        if order is None:
            raise OrderNotFoundException()
        return order

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: OrderStatus | None = None,
    ) -> tuple[Sequence[Order], int]:
        store_id = auth.require_store_id()
        rows = await self._orders.list_for_store(
            store_id, limit=limit, offset=offset, status=status
        )
        total = await self._orders.count_for_store(store_id, status=status)
        return rows, total

    # --- status transitions (Section 10 / 48) ---------------------------------

    async def update_status_as_store(
        self,
        auth: AuthContext,
        order_id: uuid.UUID,
        new_status: OrderStatus,
        *,
        ip_address: str | None = None,
    ) -> Order:
        """Store-side transition. Validated against the state machine only —
        write permission is enforced by the route dependency."""
        order = await self.get_for_store(auth, order_id)
        await self._apply_transition(
            order, new_status, actor_user_id=auth.user_id, ip_address=ip_address
        )
        return order

    async def cancel_own_order(
        self,
        auth: AuthContext,
        order_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> Order:
        """Customer-initiated cancellation, only while still cancellable."""
        order = await self.get_for_customer(auth, order_id)
        if order.status not in _CUSTOMER_CANCELLABLE:
            raise ForbiddenException(
                "This order can no longer be cancelled by the customer",
                error_code="ORDER_NOT_CANCELLABLE",
            )
        await self._apply_transition(
            order,
            OrderStatus.CANCELLED,
            actor_user_id=auth.user_id,
            ip_address=ip_address,
        )
        return order

    async def _restock(self, order: Order, *, actor_user_id: uuid.UUID) -> None:
        """Give back the stock this order claimed at creation.

        Reads the line items straight from the DB rather than the relationship
        so the caller's load strategy cannot turn this into a lazy load.
        """
        rows = await self._order_items.list_for_order(order.id, order.store_id)
        if not rows:
            return
        await self._inventory.restock_for_cancellation(
            store_id=order.store_id,
            lines=[
                StockLine(product_id=row.product_id, quantity=Decimal(row.quantity))
                for row in rows
            ],
            order_id=order.id,
            actor_user_id=actor_user_id,
        )

    async def _apply_transition(
        self,
        order: Order,
        new_status: OrderStatus,
        *,
        actor_user_id: uuid.UUID,
        ip_address: str | None,
    ) -> None:
        previous = order.status
        if new_status not in _ALLOWED_TRANSITIONS.get(previous, frozenset()):
            raise InvalidStateTransitionException(
                f"Cannot move an order from {previous.value} to {new_status.value}",
                error_code="INVALID_ORDER_TRANSITION",
                details={"from": previous.value, "to": new_status.value},
            )

        # V1.0.0.7 round 2 (Enhance.txt item 4): once the store's configured
        # cancellation window has elapsed, neither the store nor the customer
        # may cancel — both paths (cancel_own_order, update_status_as_store)
        # funnel through here, so this is the one enforcement point.
        if new_status is OrderStatus.CANCELLED:
            store = await self._stores.get_by_id(order.store_id)
            if not store.is_within_cancellation_window(order.created_at):
                raise OrderNotVoidableException(
                    "This order is past the store's cancellation window",
                    details={
                        "cancellation_window_days": store.cancellation_window_days
                    },
                )

        now = datetime.now(timezone.utc)
        order.status = new_status
        if new_status is OrderStatus.DELIVERED:
            order.completed_at = now
        if new_status is OrderStatus.CANCELLED:
            order.cancelled_at = now
        # Deliberate deferral: a cancelled/failed order does not release its
        # consumed discount usage back to the pool. `order_items` stores only
        # `discount_snapshot` (an amount), not which `Discount` row produced
        # it, so there is no way to identify what to release. Flagged for the
        # architect; fixing it needs a `discount_id` column on order_items.
        #
        # Stock, unlike discount usage, IS returned: it is a physical count, so
        # a cancelled order must give it back
        # (SUPPLIER_INVENTORY_ARCHITECTURE.md section 7.3).
        if new_status in _RESTOCKING_STATUSES:
            await self._restock(order, actor_user_id=actor_user_id)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.ORDER_STATUS_CHANGED,
            actor_user_id=actor_user_id,
            store_id=order.store_id,
            entity_type="order",
            entity_id=order.id,
            metadata={"previous_status": previous.value, "new_status": new_status.value},
            ip_address=ip_address,
        )
        await self._session.commit()
