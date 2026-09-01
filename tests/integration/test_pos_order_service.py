"""PosOrderService against the real database (V1.0.0.4).

Focus: cash/wallet completion is atomic (pos_order + stock decrement + cash
movement + receipt number, one transaction), card stays PENDING, a stock
shortfall rolls the whole sale back, idempotency, and void reverses stock +
the cash pool.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import (
    CashMovementDirection,
    CashMovementSource,
    PaymentMethod,
    PosOrderStatus,
    StockMovementReason,
)
from app.core.exceptions import BusinessRuleException, ProductOutOfStockException
from app.models.stock_movement import StockMovement
from app.models.store_cash_movement import StoreCashMovement
from app.repositories.pos_order_repository import (
    PosOrderRepository,
    StoreCashMovementRepository,
)
from app.repositories.product_repository import ProductRepository
from app.schemas.pos_order import PosOrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.pos_order_service import (
    PosOrderNotFoundException,
    PosOrderService,
)
from sqlalchemy import func, select
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _req(payment_method, *lines, key=None):
    return PosOrderCreateRequest(
        items=[
            CartLineInput(product_id=pid, quantity=qty) for pid, qty in lines
        ],
        payment_method=payment_method,
        idempotency_key=key or str(uuid.uuid4()),
    )


async def _pool(db_session, store_id) -> Decimal:
    return Decimal(
        await StoreCashMovementRepository(db_session).pool_balance(store_id) or 0
    )


async def test_cash_sale_completes_atomically(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p1 = await product_factory(
        store.id, name="Case", price=Decimal("180.00"), stock_quantity=Decimal("50")
    )
    p2 = await product_factory(
        store.id, name="Bank", price=Decimal("1450.00"), stock_quantity=Decimal("10")
    )
    svc = PosOrderService(db_session)

    order, low_stock = await svc.create(auth, _req(PaymentMethod.CASH, (p1.id, 2), (p2.id, 1)))

    assert order.status is PosOrderStatus.COMPLETED
    assert order.receipt_number == 1
    assert order.total == Decimal("1810.00")
    assert order.completed_at is not None
    assert low_stock == []

    # stock decremented
    await db_session.refresh(p1)
    await db_session.refresh(p2)
    assert p1.stock_quantity == Decimal("48")
    assert p2.stock_quantity == Decimal("9")

    # one IN cash movement for the total
    assert await _pool(db_session, store.id) == Decimal("1810.00")
    movements = (
        await db_session.execute(
            select(StoreCashMovement).where(
                StoreCashMovement.pos_order_id == order.id
            )
        )
    ).scalars().all()
    assert len(movements) == 1
    assert movements[0].direction is CashMovementDirection.IN
    assert movements[0].source is CashMovementSource.POS_SALE

    # two ORDER_SOLD ledger rows
    sold = await db_session.scalar(
        select(func.count())
        .select_from(StockMovement)
        .where(
            StockMovement.reference_id == order.id,
            StockMovement.reason == StockMovementReason.ORDER_SOLD,
        )
    )
    assert sold == 2


@pytest.mark.parametrize(
    "method",
    [PaymentMethod.WALLET_INSTAPAY, PaymentMethod.WALLET_VODAFONE],
)
async def test_wallet_sale_completes_like_cash(
    db_session, store_factory, product_factory, method
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("100.00"), stock_quantity=Decimal("5"))
    svc = PosOrderService(db_session)

    order, _ = await svc.create(auth, _req(method, (p.id, 3)))

    assert order.status is PosOrderStatus.COMPLETED
    assert order.payment_method is method
    assert await _pool(db_session, store.id) == Decimal("300.00")
    await db_session.refresh(p)
    assert p.stock_quantity == Decimal("2")


async def test_card_sale_stays_pending_with_no_side_effects(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("100.00"), stock_quantity=Decimal("5"))
    svc = PosOrderService(db_session)

    order, low_stock = await svc.create(auth, _req(PaymentMethod.CARD, (p.id, 2)))

    assert order.status is PosOrderStatus.PENDING
    assert order.receipt_number is None
    assert order.completed_at is None
    assert low_stock == []
    await db_session.refresh(p)
    assert p.stock_quantity == Decimal("5")  # untouched
    assert await _pool(db_session, store.id) == Decimal("0")


async def test_stock_shortfall_aborts_the_sale_with_no_partial_writes(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("50.00"), stock_quantity=Decimal("1"))
    store_id, product_id = store.id, p.id  # capture before the rollback
    svc = PosOrderService(db_session)

    with pytest.raises(ProductOutOfStockException):
        await svc.create(auth, _req(PaymentMethod.CASH, (product_id, 5)))

    # The caller's transaction boundary rolls back; nothing was committed.
    await db_session.rollback()
    assert await PosOrderRepository(db_session).count_for_store(store_id) == 0
    assert await _pool(db_session, store_id) == Decimal("0")
    fresh = await ProductRepository(db_session).get_for_store(product_id, store_id)
    assert fresh is not None and fresh.stock_quantity == Decimal("1")


async def test_confirm_is_idempotent(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("100.00"), stock_quantity=Decimal("20"))
    svc = PosOrderService(db_session)
    key = str(uuid.uuid4())

    first, _ = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 2), key=key))
    second, _ = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 2), key=key))

    assert first.id == second.id
    assert await PosOrderRepository(db_session).count_for_store(store.id) == 1
    await db_session.refresh(p)
    assert p.stock_quantity == Decimal("18")  # decremented once, not twice
    assert await _pool(db_session, store.id) == Decimal("200.00")


async def test_low_stock_is_flagged_on_completion(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(
        store.id,
        price=Decimal("100.00"),
        stock_quantity=Decimal("10"),
        low_stock_threshold=Decimal("8"),
    )
    svc = PosOrderService(db_session)

    _, low_stock = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 3)))

    assert len(low_stock) == 1
    assert low_stock[0].product_id == p.id
    assert low_stock[0].remaining_quantity == Decimal("7")


async def test_void_reverses_stock_and_pool(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("100.00"), stock_quantity=Decimal("20"))
    svc = PosOrderService(db_session)
    order, _ = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 5)))
    assert await _pool(db_session, store.id) == Decimal("500.00")

    voided = await svc.void(auth, order.id)

    assert voided.status is PosOrderStatus.VOIDED
    assert voided.voided_at is not None
    await db_session.refresh(p)
    assert p.stock_quantity == Decimal("20")  # fully restocked
    assert await _pool(db_session, store.id) == Decimal("0")  # compensating OUT

    # a second void is rejected
    with pytest.raises(BusinessRuleException):
        await svc.void(auth, order.id)


async def test_cannot_void_a_pending_card_order(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("100.00"), stock_quantity=Decimal("5"))
    svc = PosOrderService(db_session)
    order, _ = await svc.create(auth, _req(PaymentMethod.CARD, (p.id, 1)))

    with pytest.raises(BusinessRuleException):
        await svc.void(auth, order.id)


async def test_pos_order_of_another_store_is_not_found(
    db_session, store_factory, product_factory
):
    user_a, store_a, mem_a = await store_factory()
    user_b, store_b, mem_b = await store_factory()
    p = await product_factory(store_a.id, price=Decimal("10.00"), stock_quantity=Decimal("5"))
    svc = PosOrderService(db_session)
    order, _ = await svc.create(
        make_store_auth(user_a, store_a, mem_a), _req(PaymentMethod.CASH, (p.id, 1))
    )

    with pytest.raises(PosOrderNotFoundException):
        await svc.get(make_store_auth(user_b, store_b, mem_b), order.id)


async def test_receipt_numbers_increment_per_store(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(store.id, price=Decimal("10.00"), stock_quantity=Decimal("100"))
    svc = PosOrderService(db_session)

    o1, _ = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 1)))
    o2, _ = await svc.create(auth, _req(PaymentMethod.CASH, (p.id, 1)))
    o3, _ = await svc.create(auth, _req(PaymentMethod.CARD, (p.id, 1)))  # PENDING, no number

    assert o1.receipt_number == 1
    assert o2.receipt_number == 2
    assert o3.receipt_number is None
