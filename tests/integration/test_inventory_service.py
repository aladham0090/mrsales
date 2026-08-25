"""InventoryService and the order/stock interaction, against real Postgres.

The race tests here are the point of using a real database: the atomic
decrement and its `ck_products_stock_non_negative` backstop cannot be proven
against a mock.
"""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal

import pytest

from app.core.enums import OrderStatus, StockMovementReason
from app.core.exceptions import (
    ProductNotFoundException,
    ProductOutOfStockException,
    ValidationException,
)
from app.repositories.inventory_repository import StockMovementRepository
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.inventory_service import InventoryService, StockLine
from app.services.order_service import OrderService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _order_payload(*, store_id: uuid.UUID, product_id: uuid.UUID, quantity: int = 1):
    return OrderCreateRequest(
        store_id=store_id,
        idempotency_key=uuid.uuid4().hex,
        items=[CartLineInput(product_id=product_id, quantity=quantity)],
    )


# --- decrement / restock ----------------------------------------------------


async def test_order_decrements_stock_and_writes_a_ledger_row(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("10"))
    user, customer = await customer_factory()

    order = await OrderService(db_session).create_order(
        make_customer_auth(user, customer),
        _order_payload(store_id=store.id, product_id=product.id, quantity=3),
    )

    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("7.000")

    movements = await StockMovementRepository(db_session).list_for_product(
        store.id, product.id
    )
    assert len(movements) == 1
    assert movements[0].reason is StockMovementReason.ORDER_SOLD
    assert movements[0].quantity_delta == Decimal("-3.000")
    assert movements[0].resulting_quantity == Decimal("7.000")
    assert movements[0].reference_type == "order"
    assert order.id is not None


async def test_order_beyond_available_stock_is_rejected(
    db_session, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("2"))
    user, customer = await customer_factory()

    with pytest.raises(ProductOutOfStockException):
        await OrderService(db_session).create_order(
            make_customer_auth(user, customer),
            _order_payload(store_id=store.id, product_id=product.id, quantity=3),
        )


async def test_failed_order_leaves_stock_untouched(
    db_session, store_factory, product_factory, customer_factory
):
    """A rolled-back order must not consume stock (same discipline as discounts)."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("2"))
    user, customer = await customer_factory()

    with pytest.raises(ProductOutOfStockException):
        await OrderService(db_session).create_order(
            make_customer_auth(user, customer),
            _order_payload(store_id=store.id, product_id=product.id, quantity=5),
        )

    await db_session.rollback()
    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("2.000")


async def test_untracked_product_ignores_stock_entirely(
    db_session, store_factory, product_factory, customer_factory
):
    """`track_inventory=False` is the made-to-order escape hatch."""
    _, store, _ = await store_factory()
    product = await product_factory(
        store.id, stock_quantity=Decimal("0"), track_inventory=False
    )
    user, customer = await customer_factory()

    order = await OrderService(db_session).create_order(
        make_customer_auth(user, customer),
        _order_payload(store_id=store.id, product_id=product.id, quantity=99),
    )

    await db_session.refresh(product)
    assert order.status is OrderStatus.PENDING
    assert product.stock_quantity == Decimal("0.000")


async def test_concurrent_orders_cannot_oversell_the_last_unit(
    db_session, store_factory, product_factory, customer_factory, session_factory
):
    """Five orders race for one remaining unit. Exactly one may win, and stock
    can never go negative — the DB CHECK is the final line of defense."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("1"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)

    async def _attempt():
        async with session_factory() as session:
            try:
                await OrderService(session).create_order(
                    auth, _order_payload(store_id=store.id, product_id=product.id)
                )
                return "ok"
            except ProductOutOfStockException:
                return "out_of_stock"

    results = await asyncio.gather(*(_attempt() for _ in range(5)))

    assert results.count("ok") == 1
    async with session_factory() as session:
        refreshed = await session.get(type(product), product.id)
        assert refreshed.stock_quantity == Decimal("0.000")


async def test_cancelling_an_order_restocks(
    db_session, store_factory, product_factory, customer_factory
):
    """Deliberate deviation from the discount precedent (section 7.3): stock is
    a physical count, so a cancelled order gives it back."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id, stock_quantity=Decimal("10"))
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = OrderService(db_session)

    order = await service.create_order(
        auth, _order_payload(store_id=store.id, product_id=product.id, quantity=4)
    )
    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("6.000")

    await service.cancel_own_order(auth, order.id)

    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("10.000")

    movements = await StockMovementRepository(db_session).list_for_product(
        store.id, product.id
    )
    assert movements[0].reason is StockMovementReason.RETURN_RESTOCK


# --- manual adjustment ------------------------------------------------------


async def test_manual_adjustment_sets_absolute_quantity_and_audits(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("5"))

    updated = await InventoryService(db_session).manual_adjustment(
        auth, product.id, Decimal("12"), reason_note="stock take"
    )

    assert updated.stock_quantity == Decimal("12.000")
    movements = await StockMovementRepository(db_session).list_for_product(
        store.id, product.id
    )
    assert movements[0].reason is StockMovementReason.MANUAL_ADJUSTMENT
    assert movements[0].quantity_delta == Decimal("7.000")
    assert movements[0].notes == "stock take"


async def test_manual_adjustment_rejects_a_negative_quantity(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id)

    with pytest.raises(ValidationException):
        await InventoryService(db_session).manual_adjustment(
            make_store_auth(user, store, membership), product.id, Decimal("-1")
        )


async def test_manual_adjustment_cannot_reach_another_stores_product(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    foreign = await product_factory(store_b.id)

    with pytest.raises(ProductNotFoundException):
        await InventoryService(db_session).manual_adjustment(
            make_store_auth(user_a, store_a, membership_a), foreign.id, Decimal("5")
        )


async def test_decrement_rejects_a_non_positive_quantity(db_session, store_factory, product_factory):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)

    with pytest.raises(ValidationException):
        await InventoryService(db_session).decrement_for_order(
            store_id=store.id,
            lines=[StockLine(product_id=product.id, quantity=Decimal("0"))],
        )
