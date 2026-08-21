"""Phase 7: OrderService against the real database.

Covers ARCHITECTURE.md section 10's decisions: single-transaction order
creation, idempotency via the (customer_id, idempotency_key) unique
constraint, atomic discount consumption inside the order transaction, and
the order status state machine.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.enums import DiscountType, OrderStatus, StoreStatus
from app.core.exceptions import (
    BusinessRuleException,
    DiscountExhaustedException,
    ForbiddenException,
    InvalidStateTransitionException,
    OrderNotFoundException,
    ProductNotFoundException,
)
from app.models.discount import Discount
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.order_service import OrderService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _add_discount(
    db_session,
    store_id: uuid.UUID,
    *,
    product_id: uuid.UUID | None = None,
    value: Decimal = Decimal("10.00"),
    max_uses: int | None = None,
) -> Discount:
    now = datetime.now(timezone.utc)
    discount = Discount(
        store_id=store_id,
        product_id=product_id,
        name="Order test discount",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=value,
        start_at=now - timedelta(minutes=5),
        end_at=now + timedelta(days=1),
        max_uses=max_uses,
        current_uses=0,
        is_active=True,
    )
    db_session.add(discount)
    await db_session.commit()
    return discount


def _create_payload(
    *, store_id: uuid.UUID, product_id: uuid.UUID, quantity: int = 1, key: str | None = None
) -> OrderCreateRequest:
    return OrderCreateRequest(
        store_id=store_id,
        items=[CartLineInput(product_id=product_id, quantity=quantity)],
        idempotency_key=key or uuid.uuid4().hex,
    )


# --- creation: money, snapshots, transaction shape --------------------------


async def test_create_order_computes_totals_server_side_and_snapshots_items(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("50.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id, quantity=2)
    )

    assert order.subtotal == Decimal("100.00")
    assert order.total == Decimal("100.00")
    assert order.status == OrderStatus.PENDING
    assert len(order.items) == 1
    item = order.items[0]
    assert item.product_name_snapshot == product.name
    assert item.unit_price_snapshot == Decimal("50.00")
    assert item.line_total == Decimal("100.00")


async def test_create_order_rejects_products_from_another_store(
    db_session, store_factory, product_factory, customer_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    with pytest.raises(ProductNotFoundException):
        await service.create_order(
            auth,
            _create_payload(store_id=store_a.id, product_id=foreign_product.id),
        )


async def test_create_order_rejects_inactive_store(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory(status=StoreStatus.SUSPENDED, is_active=False)
    product = await product_factory(store.id)
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    with pytest.raises(BusinessRuleException):
        await service.create_order(
            auth, _create_payload(store_id=store.id, product_id=product.id)
        )


async def test_create_order_rejects_deactivated_customer(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    user, customer = await customer_factory(active=False)
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    with pytest.raises(Exception):
        await service.create_order(
            auth, _create_payload(store_id=store.id, product_id=product.id)
        )


# --- idempotency (Section 16 / 47) -----------------------------------------


async def test_retry_with_same_idempotency_key_returns_the_same_order(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("20.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)
    key = uuid.uuid4().hex

    first = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id, key=key)
    )
    second = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id, key=key)
    )

    assert first.id == second.id
    rows, total = await service.list_for_customer(auth)
    assert total == 1


async def test_concurrent_identical_submits_create_only_one_order(
    db_session, store_factory, product_factory, customer_factory, session_factory
):
    """The unique constraint, not the pre-check, is what wins this race."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("15.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    key = uuid.uuid4().hex

    async def _attempt():
        async with session_factory() as session:
            service = OrderService(session)
            order = await service.create_order(
                auth,
                _create_payload(store_id=store.id, product_id=product.id, key=key),
            )
            return order.id

    results = await asyncio.gather(*(_attempt() for _ in range(5)))
    assert len(set(results)) == 1

    async with session_factory() as session:
        rows, total = await OrderService(session).list_for_customer(auth)
        assert total == 1


# --- discount consumption is atomic and inside the order transaction --------


async def test_discount_use_is_consumed_when_order_is_created(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    discount = await _add_discount(db_session, store.id, max_uses=1)
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id)
    )
    assert order.discount_total == Decimal("10.00")

    await db_session.refresh(discount)
    assert discount.current_uses == 1


async def test_already_exhausted_discount_is_simply_not_offered(
    db_session, store_factory, product_factory, customer_factory
):
    """An exhausted discount is excluded at candidate-selection time
    (DiscountRepository.list_applicable filters current_uses < max_uses), so
    the order still succeeds — just without that discount applied."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    discount = await _add_discount(db_session, store.id, max_uses=1)
    discount.current_uses = 1  # already exhausted
    await db_session.commit()

    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id)
    )
    assert order.discount_total == Decimal("0.00")
    await db_session.refresh(discount)
    assert discount.current_uses == 1  # unchanged, not double-consumed


async def test_concurrent_orders_cannot_oversell_the_last_discount_use(
    db_session, store_factory, product_factory, customer_factory, session_factory
):
    """Several orders race for a discount with exactly one use left. Depending
    on timing, a late-starting attempt may re-query candidates after the
    discount is already exhausted (succeeds, no discount applied), or an
    attempt may be quoted the discount and then lose the atomic conditional
    UPDATE inside consume_for_order (order creation fails rather than
    silently dropping a discount the customer was quoted). Either individual
    outcome is correct; what must hold regardless of exact timing is the
    invariant ARCHITECTURE.md section 9 exists for: current_uses can never
    exceed max_uses, and at most one attempt ever actually claims the use."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    discount = await _add_discount(db_session, store.id, max_uses=1)
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)

    async def _attempt():
        async with session_factory() as session:
            try:
                order = await OrderService(session).create_order(
                    auth, _create_payload(store_id=store.id, product_id=product.id)
                )
                return ("ok", order.discount_total)
            except DiscountExhaustedException:
                return ("exhausted", None)

    results = await asyncio.gather(*(_attempt() for _ in range(5)))
    discounted = [r for r in results if r[0] == "ok" and r[1] == Decimal("10.00")]
    assert len(discounted) == 1  # at most one attempt ever claims the use

    async with session_factory() as session:
        refreshed = await session.get(type(discount), discount.id)
        assert refreshed.current_uses == 1
        assert refreshed.current_uses <= refreshed.max_uses


# --- reads & tenant scoping --------------------------------------------------


async def test_customer_cannot_read_another_customers_order(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    owner_user, owner_customer = await customer_factory()
    other_user, other_customer = await customer_factory()

    service = OrderService(db_session)
    order = await service.create_order(
        make_customer_auth(owner_user, owner_customer),
        _create_payload(store_id=store.id, product_id=product.id),
    )

    with pytest.raises(OrderNotFoundException):
        await service.get_for_customer(
            make_customer_auth(other_user, other_customer), order.id
        )


async def test_store_cannot_read_another_stores_order(
    db_session, store_factory, product_factory, customer_factory
):
    _, store_a, _ = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    product = await product_factory(store_a.id)
    user, customer = await customer_factory()

    service = OrderService(db_session)
    order = await service.create_order(
        make_customer_auth(user, customer),
        _create_payload(store_id=store_a.id, product_id=product.id),
    )

    with pytest.raises(OrderNotFoundException):
        await service.get_for_store(
            make_store_auth(user_b, store_b, membership_b), order.id
        )


# --- state machine (Section 10) ---------------------------------------------


async def test_valid_transition_sequence_succeeds(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)
    cust_user, customer = await customer_factory()
    service = OrderService(db_session)

    order = await service.create_order(
        make_customer_auth(cust_user, customer),
        _create_payload(store_id=store.id, product_id=product.id),
    )
    store_auth = make_store_auth(user, store, membership)

    order = await service.update_status_as_store(
        store_auth, order.id, OrderStatus.CONFIRMED
    )
    assert order.status == OrderStatus.CONFIRMED
    order = await service.update_status_as_store(
        store_auth, order.id, OrderStatus.PROCESSING
    )
    assert order.status == OrderStatus.PROCESSING
    order = await service.update_status_as_store(
        store_auth, order.id, OrderStatus.OUT_FOR_DELIVERY
    )
    assert order.status == OrderStatus.OUT_FOR_DELIVERY
    order = await service.update_status_as_store(
        store_auth, order.id, OrderStatus.DELIVERED
    )
    assert order.status == OrderStatus.DELIVERED
    assert order.completed_at is not None


async def test_invalid_transition_is_rejected(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)
    cust_user, customer = await customer_factory()
    service = OrderService(db_session)

    order = await service.create_order(
        make_customer_auth(cust_user, customer),
        _create_payload(store_id=store.id, product_id=product.id),
    )
    store_auth = make_store_auth(user, store, membership)

    # PENDING -> OUT_FOR_DELIVERY skips CONFIRMED/PROCESSING: not allowed.
    with pytest.raises(InvalidStateTransitionException):
        await service.update_status_as_store(
            store_auth, order.id, OrderStatus.OUT_FOR_DELIVERY
        )


async def test_terminal_status_has_no_further_transitions(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)
    cust_user, customer = await customer_factory()
    service = OrderService(db_session)

    order = await service.create_order(
        make_customer_auth(cust_user, customer),
        _create_payload(store_id=store.id, product_id=product.id),
    )
    store_auth = make_store_auth(user, store, membership)
    order = await service.update_status_as_store(
        store_auth, order.id, OrderStatus.CANCELLED
    )
    assert order.status == OrderStatus.CANCELLED
    assert order.cancelled_at is not None

    with pytest.raises(InvalidStateTransitionException):
        await service.update_status_as_store(
            store_auth, order.id, OrderStatus.CONFIRMED
        )


async def test_customer_can_cancel_pending_order(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        auth, _create_payload(store_id=store.id, product_id=product.id)
    )
    cancelled = await service.cancel_own_order(auth, order.id)
    assert cancelled.status == OrderStatus.CANCELLED


async def test_customer_cannot_cancel_an_out_for_delivery_order(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)
    cust_user, customer = await customer_factory()
    customer_auth = make_customer_auth(cust_user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        customer_auth, _create_payload(store_id=store.id, product_id=product.id)
    )
    store_auth = make_store_auth(user, store, membership)
    await service.update_status_as_store(store_auth, order.id, OrderStatus.CONFIRMED)
    await service.update_status_as_store(store_auth, order.id, OrderStatus.PROCESSING)
    await service.update_status_as_store(
        store_auth, order.id, OrderStatus.OUT_FOR_DELIVERY
    )

    with pytest.raises(ForbiddenException):
        await service.cancel_own_order(customer_auth, order.id)
