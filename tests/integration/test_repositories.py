"""Phase 4: repository behaviour against the real database.

Focus is on the two properties a repository must guarantee:
  1. tenant scoping — a store_id argument is not advisory (Section 3);
  2. atomicity of the discount usage counter (Section 12).
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.enums import DiscountType, OrderStatus
from app.models.discount import Discount
from app.models.order import Order
from app.models.order_item import OrderItem
from app.repositories.discount_repository import (
    DiscountRepository,
    SessionDiscountStepRepository,
)
from app.repositories.order_repository import OrderRepository
from app.repositories.product_repository import ProductRepository

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _discount(
    store_id: uuid.UUID,
    *,
    product_id: uuid.UUID | None = None,
    value: Decimal = Decimal("10.00"),
    discount_type: DiscountType = DiscountType.PERCENTAGE,
    max_uses: int | None = None,
    current_uses: int = 0,
    active: bool = True,
    starts_in: timedelta = timedelta(minutes=-5),
    ends_in: timedelta | None = timedelta(days=1),
    steps: list | None = None,
    max_step: int | None = None,
) -> Discount:
    now = datetime.now(timezone.utc)
    return Discount(
        store_id=store_id,
        product_id=product_id,
        name="Test discount",
        discount_type=discount_type,
        discount_value=value,
        start_at=now + starts_in,
        end_at=(now + ends_in) if ends_in else None,
        max_uses=max_uses,
        current_uses=current_uses,
        is_active=active,
        steps=steps,
        max_step=max_step,
    )


# --- tenant scoping ---------------------------------------------------------


async def test_product_get_for_store_rejects_other_store(
    db_session, store_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    product = await product_factory(store_a.id)
    repository = ProductRepository(db_session)

    assert await repository.get_for_store(product.id, store_a.id) is not None
    # Same valid product id, wrong tenant: invisible, not merely forbidden.
    assert await repository.get_for_store(product.id, store_b.id) is None


async def test_product_update_for_store_rejects_other_store(
    db_session, store_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    product = await product_factory(store_a.id, price=Decimal("50.00"))
    repository = ProductRepository(db_session)

    rowcount = await repository.update_for_store(
        product.id, store_b.id, {"price": Decimal("1.00")}
    )
    await db_session.commit()

    assert rowcount == 0
    refreshed = await repository.get_for_store(product.id, store_a.id)
    assert refreshed.price == Decimal("50.00")


async def test_product_list_for_store_is_isolated(
    db_session, store_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    await product_factory(store_a.id, name="A-1")
    await product_factory(store_a.id, name="A-2")
    await product_factory(store_b.id, name="B-1")
    repository = ProductRepository(db_session)

    names_a = {p.name for p in await repository.list_for_store(store_a.id)}
    names_b = {p.name for p in await repository.list_for_store(store_b.id)}

    assert names_a == {"A-1", "A-2"}
    assert names_b == {"B-1"}


async def test_soft_delete_hides_product_but_keeps_the_row(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    repository = ProductRepository(db_session)

    assert await repository.soft_delete(product.id, store.id) == 1
    await db_session.commit()

    assert await repository.get_for_store(product.id, store.id) is None
    kept = await repository.get_for_store(product.id, store.id, include_deleted=True)
    assert kept is not None and kept.deleted_at is not None


async def test_public_search_excludes_inactive_store(
    db_session, store_factory, product_factory
):
    from app.core.enums import StoreStatus

    _, active_store, _ = await store_factory()
    _, inactive_store, _ = await store_factory(
        status=StoreStatus.DEACTIVATED, is_active=False
    )
    await product_factory(active_store.id, name="Visible widget")
    await product_factory(inactive_store.id, name="Hidden widget")
    repository = ProductRepository(db_session)

    found = await repository.search_public(query="widget")

    assert [p.name for p in found] == ["Visible widget"]


async def test_order_scoping_is_two_sided(
    db_session, store_factory, customer_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    _, customer = await customer_factory()
    _, other_customer = await customer_factory()
    product = await product_factory(store_a.id)

    order = Order(
        customer_id=customer.id,
        store_id=store_a.id,
        idempotency_key="key-1",
        status=OrderStatus.PENDING,
        subtotal=Decimal("100.00"),
        discount_total=Decimal("0.00"),
        delivery_fee=Decimal("0.00"),
        total=Decimal("100.00"),
        currency="EGP",
    )
    order.items = [
        OrderItem(
            product_id=product.id,
            product_name_snapshot=product.name,
            unit_price_snapshot=Decimal("100.00"),
            quantity=1,
            discount_snapshot=Decimal("0.00"),
            line_total=Decimal("100.00"),
        )
    ]
    db_session.add(order)
    await db_session.commit()
    repository = OrderRepository(db_session)

    assert await repository.get_for_store(order.id, store_a.id) is not None
    assert await repository.get_for_store(order.id, store_b.id) is None
    assert await repository.get_for_customer(order.id, customer.id) is not None
    assert await repository.get_for_customer(order.id, other_customer.id) is None


async def test_idempotency_key_unique_per_customer(
    db_session, store_factory, customer_factory
):
    """The DB constraint, not the service, is the real guarantee (Section 16)."""
    _, store, _ = await store_factory()
    _, customer = await customer_factory()

    def _order(key: str) -> Order:
        return Order(
            customer_id=customer.id,
            store_id=store.id,
            idempotency_key=key,
            status=OrderStatus.PENDING,
            subtotal=Decimal("10.00"),
            discount_total=Decimal("0.00"),
            delivery_fee=Decimal("0.00"),
            total=Decimal("10.00"),
            currency="EGP",
        )

    db_session.add(_order("dup"))
    await db_session.commit()
    db_session.add(_order("dup"))

    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


# --- discount usage atomicity ----------------------------------------------


async def test_consume_usage_stops_at_max_uses(db_session, store_factory):
    _, store, _ = await store_factory()
    discount = _discount(store.id, max_uses=2)
    db_session.add(discount)
    await db_session.commit()
    repository = DiscountRepository(db_session)

    assert await repository.consume_usage(discount.id, store.id) is True
    assert await repository.consume_usage(discount.id, store.id) is True
    # Third attempt must fail rather than exceed the ceiling.
    assert await repository.consume_usage(discount.id, store.id) is False
    await db_session.commit()

    await db_session.refresh(discount)
    assert discount.current_uses == 2


async def test_consume_usage_rejects_other_store(db_session, store_factory):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    discount = _discount(store_a.id, max_uses=5)
    db_session.add(discount)
    await db_session.commit()

    consumed = await DiscountRepository(db_session).consume_usage(
        discount.id, store_b.id
    )

    assert consumed is False


async def test_consume_usage_rejects_expired_discount(db_session, store_factory):
    _, store, _ = await store_factory()
    expired = _discount(
        store.id, starts_in=timedelta(days=-10), ends_in=timedelta(days=-1)
    )
    db_session.add(expired)
    await db_session.commit()

    assert await DiscountRepository(db_session).consume_usage(expired.id, store.id) is False


async def test_concurrent_consume_usage_cannot_oversell(
    session_factory, store_factory, db_session
):
    """Two simultaneous checkouts, max_uses=1: exactly one may win.

    This is the race that a read-check-write implementation loses.
    """
    _, store, _ = await store_factory()
    discount = _discount(store.id, max_uses=1)
    db_session.add(discount)
    await db_session.commit()

    async def _attempt() -> bool:
        async with session_factory() as session:
            claimed = await DiscountRepository(session).consume_usage(
                discount.id, store.id
            )
            await session.commit()
            return claimed

    results = await asyncio.gather(_attempt(), _attempt())

    assert sorted(results) == [False, True]
    await db_session.refresh(discount)
    assert discount.current_uses == 1


async def test_release_usage_never_goes_negative(db_session, store_factory):
    _, store, _ = await store_factory()
    discount = _discount(store.id, max_uses=3, current_uses=0)
    db_session.add(discount)
    await db_session.commit()
    repository = DiscountRepository(db_session)

    assert await repository.release_usage(discount.id, store.id) is False
    await db_session.commit()

    await db_session.refresh(discount)
    assert discount.current_uses == 0


async def test_list_applicable_excludes_exhausted_and_out_of_window(
    db_session, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    usable = _discount(store.id, product_id=product.id, value=Decimal("5"))
    exhausted = _discount(store.id, max_uses=1, current_uses=1)
    not_started = _discount(
        store.id, starts_in=timedelta(days=1), ends_in=timedelta(days=2)
    )
    inactive = _discount(store.id, active=False)
    db_session.add_all([usable, exhausted, not_started, inactive])
    await db_session.commit()

    applicable = await DiscountRepository(db_session).list_applicable(
        store.id, [product.id]
    )

    assert [d.id for d in applicable] == [usable.id]


# --- ladder step storage ----------------------------------------------------


async def test_first_ladder_step_is_unique_per_session_product(
    db_session, store_factory, product_factory, customer_factory
):
    from app.models.chat_session import ChatSession

    _, store, _ = await store_factory()
    _, customer = await customer_factory()
    product = await product_factory(store.id)
    discount = _discount(store.id, product_id=product.id, steps=[5, 10], max_step=1)
    session_row = ChatSession(
        customer_id=customer.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add_all([discount, session_row])
    await db_session.commit()
    repository = SessionDiscountStepRepository(db_session)

    await repository.create_first_step(
        session_id=session_row.id,
        product_id=product.id,
        discount_id=discount.id,
        step_index=0,
    )
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await repository.create_first_step(
            session_id=session_row.id,
            product_id=product.id,
            discount_id=discount.id,
            step_index=0,
        )
    await db_session.rollback()


async def test_advance_step_refuses_beyond_max_step(
    db_session, store_factory, product_factory, customer_factory
):
    from app.models.chat_session import ChatSession

    _, store, _ = await store_factory()
    _, customer = await customer_factory()
    product = await product_factory(store.id)
    discount = _discount(store.id, product_id=product.id, steps=[5, 10], max_step=1)
    session_row = ChatSession(
        customer_id=customer.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add_all([discount, session_row])
    await db_session.commit()
    repository = SessionDiscountStepRepository(db_session)
    await repository.create_first_step(
        session_id=session_row.id,
        product_id=product.id,
        discount_id=discount.id,
        step_index=1,
    )
    await db_session.commit()

    advanced = await repository.advance_step(
        session_id=session_row.id,
        product_id=product.id,
        from_step=1,
        max_step=1,
        max_escalations=5,
    )

    assert advanced is False
