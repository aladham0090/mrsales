"""OrderDispatchService against the real database (V1.0.0.5).

Focus: placing a delivery order auto-creates exactly one PENDING dispatch; a
non-delivery order creates none; an idempotent order replay does not
double-create; claim is race-safe and moves PENDING -> CLAIMED; the advance
path CLAIMED -> PICKED_UP -> DELIVERED works and illegal jumps / non-assignee
updates are rejected.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import DispatchStatus, Role
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    ForbiddenException,
)
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.order_dispatch_service import OrderDispatchService
from app.services.order_service import OrderService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _order_payload(store_id, product_id, *, delivery, key=None):
    return OrderCreateRequest(
        store_id=store_id,
        items=[CartLineInput(product_id=product_id, quantity=1)],
        delivery_requested=delivery,
        shipping_address="12 Palm St, Cairo" if delivery else None,
        idempotency_key=key or uuid.uuid4().hex,
    )


async def _dispatch_for(db_session, order_id):
    from app.repositories.order_dispatch_repository import (
        OrderDispatchRepository,
    )

    return await OrderDispatchRepository(db_session).get_by_order(order_id)


async def test_delivery_order_auto_creates_one_pending_dispatch(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory(delivery_enabled=True, delivery_fee=Decimal("20.00"))
    product = await product_factory(store.id, price=Decimal("100.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)

    order = await OrderService(db_session).create_order(
        auth, _order_payload(store.id, product.id, delivery=True)
    )

    dispatch = await _dispatch_for(db_session, order.id)
    assert dispatch is not None
    assert dispatch.status is DispatchStatus.PENDING
    assert dispatch.store_id == store.id
    assert dispatch.shipping_address == "12 Palm St, Cairo"
    assert dispatch.assigned_user_id is None


async def test_non_delivery_order_creates_no_dispatch(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("100.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)

    order = await OrderService(db_session).create_order(
        auth, _order_payload(store.id, product.id, delivery=False)
    )

    assert await _dispatch_for(db_session, order.id) is None


async def test_idempotent_order_replay_does_not_double_create_dispatch(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory(delivery_enabled=True, delivery_fee=Decimal("20.00"))
    product = await product_factory(store.id, price=Decimal("100.00"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    svc = OrderService(db_session)
    key = uuid.uuid4().hex

    first = await svc.create_order(
        auth, _order_payload(store.id, product.id, delivery=True, key=key)
    )
    second = await svc.create_order(
        auth, _order_payload(store.id, product.id, delivery=True, key=key)
    )
    assert first.id == second.id

    from app.repositories.order_dispatch_repository import (
        OrderDispatchRepository,
    )
    from sqlalchemy import func, select
    from app.models.order_dispatch import OrderDispatch

    count = await db_session.scalar(
        select(func.count())
        .select_from(OrderDispatch)
        .where(OrderDispatch.order_id == first.id)
    )
    assert count == 1


async def test_claim_moves_pending_to_claimed_and_is_race_safe(
    db_session, store_factory, product_factory, customer_factory, add_store_member
):
    _, store, _ = await store_factory(delivery_enabled=True, delivery_fee=Decimal("20.00"))
    product = await product_factory(store.id, price=Decimal("100.00"))
    cust_user, customer = await customer_factory()
    order = await OrderService(db_session).create_order(
        make_customer_auth(cust_user, customer),
        _order_payload(store.id, product.id, delivery=True),
    )
    dispatch = await _dispatch_for(db_session, order.id)

    agent1_user, agent1 = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    agent2_user, agent2 = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    svc = OrderDispatchService(db_session)

    claimed = await svc.claim(
        make_store_auth(agent1_user, store, agent1), dispatch.id
    )
    assert claimed.status is DispatchStatus.CLAIMED
    assert claimed.assigned_user_id == agent1_user.id

    # A second claim by anyone loses.
    with pytest.raises(ConflictException) as exc:
        await svc.claim(
            make_store_auth(agent2_user, store, agent2), dispatch.id
        )
    assert exc.value.error_code == "DISPATCH_ALREADY_CLAIMED"


async def test_advance_path_and_illegal_transitions(
    db_session, store_factory, product_factory, customer_factory, add_store_member
):
    _, store, _ = await store_factory(delivery_enabled=True, delivery_fee=Decimal("20.00"))
    product = await product_factory(store.id, price=Decimal("100.00"))
    cust_user, customer = await customer_factory()
    order = await OrderService(db_session).create_order(
        make_customer_auth(cust_user, customer),
        _order_payload(store.id, product.id, delivery=True),
    )
    dispatch = await _dispatch_for(db_session, order.id)

    agent_user, agent = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    other_user, other = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    agent_auth = make_store_auth(agent_user, store, agent)
    svc = OrderDispatchService(db_session)

    # Cannot skip straight to PICKED_UP before claiming.
    with pytest.raises(BusinessRuleException) as exc:
        await svc.advance(agent_auth, dispatch.id, DispatchStatus.PICKED_UP)
    assert exc.value.error_code == "DISPATCH_INVALID_TRANSITION"

    await svc.claim(agent_auth, dispatch.id)

    # A different agent cannot advance someone else's delivery.
    with pytest.raises(ForbiddenException) as exc:
        await svc.advance(
            make_store_auth(other_user, store, other),
            dispatch.id,
            DispatchStatus.PICKED_UP,
        )
    assert exc.value.error_code == "DISPATCH_NOT_ASSIGNEE"

    picked = await svc.advance(
        agent_auth, dispatch.id, DispatchStatus.PICKED_UP
    )
    assert picked.status is DispatchStatus.PICKED_UP
    assert picked.picked_up_at is not None

    # Cannot jump PICKED_UP -> CLAIMED backwards.
    with pytest.raises(BusinessRuleException):
        await svc.advance(agent_auth, dispatch.id, DispatchStatus.CLAIMED)

    delivered = await svc.advance(
        agent_auth, dispatch.id, DispatchStatus.DELIVERED
    )
    assert delivered.status is DispatchStatus.DELIVERED
    assert delivered.delivered_at is not None

    # A DELIVERED dispatch drops off the open queue.
    queue = await svc.queue(agent_auth)
    assert all(d.id != dispatch.id for d in queue)
