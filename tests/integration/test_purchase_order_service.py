"""PurchaseOrderService against the real database.

The races here (concurrent payment, concurrent receipt) are why this runs on
real Postgres: the conditional UPDATEs and their CHECK constraints are the
thing under test.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.enums import (
    PurchaseOrderPaymentStatus,
    PurchaseOrderStatus,
    StockMovementReason,
)
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    InvalidStateTransitionException,
    ProductNotFoundException,
    PurchaseOrderNotFoundException,
    SupplierNotFoundException,
)
from app.repositories.inventory_repository import StockMovementRepository
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderLineInput,
    PurchaseOrderReceiveLineInput,
    PurchaseOrderReceiveRequest,
)
from app.schemas.supplier import ProductSupplierLinkRequest, SupplierCreateRequest
from app.services.purchase_order_service import PurchaseOrderService
from app.services.supplier_service import SupplierService
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _supplier(db_session, auth, name: str = "Acme"):
    return await SupplierService(db_session).create(
        auth, SupplierCreateRequest(name=name)
    )


async def _linked_product(db_session, auth, supplier, product, cost: str):
    await SupplierService(db_session).link_product(
        auth,
        supplier.id,
        ProductSupplierLinkRequest(product_id=product.id, cost_price=Decimal(cost)),
    )


# --- creation: server-side totals -------------------------------------------


async def test_create_draft_computes_totals_from_linked_cost_price(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    supplier = await _supplier(db_session, auth)
    product = await product_factory(store.id)
    await _linked_product(db_session, auth, supplier, product, "25.00")

    purchase_order = await PurchaseOrderService(db_session).create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[PurchaseOrderLineInput(product_id=product.id, quantity=Decimal("4"))],
            tax_total=Decimal("10.00"),
        ),
    )

    assert purchase_order.subtotal == Decimal("100.00")
    assert purchase_order.tax_total == Decimal("10.00")
    assert purchase_order.total_cost == Decimal("110.00")
    assert purchase_order.remaining_amount == Decimal("110.00")
    assert purchase_order.status is PurchaseOrderStatus.DRAFT
    assert purchase_order.payment_status is PurchaseOrderPaymentStatus.UNPAID
    assert purchase_order.po_number == "PO-000001"


async def test_per_line_cost_override_is_still_multiplied_server_side(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    supplier = await _supplier(db_session, auth)
    product = await product_factory(store.id)

    purchase_order = await PurchaseOrderService(db_session).create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal("3"),
                    unit_cost=Decimal("12.34"),
                )
            ],
        ),
    )

    assert purchase_order.items[0].line_total == Decimal("37.02")
    assert purchase_order.total_cost == Decimal("37.02")


async def test_line_without_a_cost_or_link_is_rejected(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    supplier = await _supplier(db_session, auth)
    product = await product_factory(store.id)

    with pytest.raises(BusinessRuleException) as exc:
        await PurchaseOrderService(db_session).create_draft(
            auth,
            PurchaseOrderCreateRequest(
                supplier_id=supplier.id,
                items=[
                    PurchaseOrderLineInput(product_id=product.id, quantity=Decimal("1"))
                ],
            ),
        )
    assert exc.value.error_code == "MISSING_SUPPLIER_COST"


async def test_po_numbers_increment_per_store(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    supplier = await _supplier(db_session, auth)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)

    numbers = []
    for _ in range(3):
        purchase_order = await service.create_draft(
            auth,
            PurchaseOrderCreateRequest(
                supplier_id=supplier.id,
                items=[
                    PurchaseOrderLineInput(
                        product_id=product.id,
                        quantity=Decimal("1"),
                        unit_cost=Decimal("5.00"),
                    )
                ],
            ),
        )
        numbers.append(purchase_order.po_number)

    assert numbers == ["PO-000001", "PO-000002", "PO-000003"]


async def test_cannot_order_from_another_stores_supplier(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    foreign_supplier = await _supplier(
        db_session, make_store_auth(user_b, store_b, membership_b)
    )
    product = await product_factory(store_a.id)

    with pytest.raises(SupplierNotFoundException):
        await PurchaseOrderService(db_session).create_draft(
            make_store_auth(user_a, store_a, membership_a),
            PurchaseOrderCreateRequest(
                supplier_id=foreign_supplier.id,
                items=[
                    PurchaseOrderLineInput(
                        product_id=product.id,
                        quantity=Decimal("1"),
                        unit_cost=Decimal("1.00"),
                    )
                ],
            ),
        )


async def test_cannot_order_another_stores_product(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    auth = make_store_auth(user_a, store_a, membership_a)
    supplier = await _supplier(db_session, auth)
    foreign_product = await product_factory(store_b.id)

    with pytest.raises(ProductNotFoundException):
        await PurchaseOrderService(db_session).create_draft(
            auth,
            PurchaseOrderCreateRequest(
                supplier_id=supplier.id,
                items=[
                    PurchaseOrderLineInput(
                        product_id=foreign_product.id,
                        quantity=Decimal("1"),
                        unit_cost=Decimal("1.00"),
                    )
                ],
            ),
        )


# --- lifecycle: send / receive ----------------------------------------------


async def _sent_po(db_session, auth, store, product, *, quantity: str = "10"):
    supplier = await _supplier(db_session, auth, name=f"S-{uuid.uuid4().hex[:6]}")
    service = PurchaseOrderService(db_session)
    purchase_order = await service.create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal(quantity),
                    unit_cost=Decimal("10.00"),
                )
            ],
        ),
    )
    return await service.send(auth, purchase_order.id)


async def test_only_a_draft_can_be_sent(db_session, store_factory, product_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product)

    assert purchase_order.status is PurchaseOrderStatus.SENT
    assert purchase_order.sent_at is not None

    with pytest.raises(InvalidStateTransitionException):
        await service.send(auth, purchase_order.id)


async def test_partial_then_full_receipt_moves_status_and_stock(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="10")
    item_id = purchase_order.items[0].id

    partial = await service.receive(
        auth,
        purchase_order.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=item_id, quantity_received_now=Decimal("4")
                )
            ]
        ),
    )
    assert partial.status is PurchaseOrderStatus.PARTIALLY_RECEIVED
    assert partial.received_at is None
    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("4.000")

    full = await service.receive(
        auth,
        purchase_order.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=item_id, quantity_received_now=Decimal("6")
                )
            ]
        ),
    )
    assert full.status is PurchaseOrderStatus.RECEIVED
    assert full.received_at is not None
    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("10.000")

    movements = await StockMovementRepository(db_session).list_for_product(
        store.id, product.id
    )
    assert len(movements) == 2
    assert all(
        m.reason is StockMovementReason.PURCHASE_RECEIVED for m in movements
    )
    assert all(m.reference_type == "purchase_order" for m in movements)


async def test_over_receiving_is_rejected(db_session, store_factory, product_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="5")

    with pytest.raises(BusinessRuleException) as exc:
        await service.receive(
            auth,
            purchase_order.id,
            PurchaseOrderReceiveRequest(
                lines=[
                    PurchaseOrderReceiveLineInput(
                        item_id=purchase_order.items[0].id,
                        quantity_received_now=Decimal("6"),
                    )
                ]
            ),
        )
    assert exc.value.error_code == "RECEIVED_EXCEEDS_ORDERED"

    await db_session.rollback()
    await db_session.refresh(product)
    assert product.stock_quantity == Decimal("0.000")


async def test_a_draft_cannot_be_received(db_session, store_factory, product_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    supplier = await _supplier(db_session, auth)
    service = PurchaseOrderService(db_session)
    purchase_order = await service.create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal("1"),
                    unit_cost=Decimal("1.00"),
                )
            ],
        ),
    )

    with pytest.raises(InvalidStateTransitionException):
        await service.receive(
            auth,
            purchase_order.id,
            PurchaseOrderReceiveRequest(
                lines=[
                    PurchaseOrderReceiveLineInput(
                        item_id=purchase_order.items[0].id,
                        quantity_received_now=Decimal("1"),
                    )
                ]
            ),
        )


# --- payments ----------------------------------------------------------------


async def test_payments_accumulate_and_derive_status(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="10")

    partial = await service.record_payment(
        auth, purchase_order.id, Decimal("40.00"), method="cash"
    )
    assert partial.amount_paid == Decimal("40.00")
    assert partial.remaining_amount == Decimal("60.00")
    assert partial.payment_status is PurchaseOrderPaymentStatus.PARTIALLY_PAID

    paid = await service.record_payment(auth, purchase_order.id, Decimal("60.00"))
    assert paid.amount_paid == Decimal("100.00")
    assert paid.remaining_amount == Decimal("0.00")
    assert paid.payment_status is PurchaseOrderPaymentStatus.PAID

    ledger = await service.list_payments(auth, purchase_order.id)
    assert len(ledger) == 2
    assert sum(p.amount for p in ledger) == Decimal("100.00")


async def test_overpayment_is_rejected(db_session, store_factory, product_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="10")

    with pytest.raises(ConflictException) as exc:
        await service.record_payment(auth, purchase_order.id, Decimal("100.01"))
    assert exc.value.error_code == "PAYMENT_EXCEEDS_REMAINING"


async def test_concurrent_payments_cannot_overpay(
    db_session, store_factory, product_factory, session_factory
):
    """Five payments race for the last of the balance. The conditional UPDATE
    plus ck_purchase_orders_paid_within_total must keep amount_paid <=
    total_cost no matter the interleaving."""
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="10")
    po_id = purchase_order.id

    async def _attempt():
        async with session_factory() as session:
            try:
                await PurchaseOrderService(session).record_payment(
                    auth, po_id, Decimal("100.00")
                )
                return "ok"
            except ConflictException:
                return "rejected"

    results = await asyncio.gather(*(_attempt() for _ in range(5)))

    assert results.count("ok") == 1
    async with session_factory() as session:
        refreshed = await PurchaseOrderService(session).get(auth, po_id)
        assert refreshed.amount_paid == Decimal("100.00")
        assert refreshed.amount_paid <= refreshed.total_cost


async def test_overdue_status_when_due_date_has_passed(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    supplier = await _supplier(db_session, auth)
    service = PurchaseOrderService(db_session)
    purchase_order = await service.create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal("1"),
                    unit_cost=Decimal("50.00"),
                )
            ],
            due_date=date.today() - timedelta(days=1),
        ),
    )

    updated = await service.record_payment(auth, purchase_order.id, Decimal("10.00"))

    assert updated.payment_status is PurchaseOrderPaymentStatus.OVERDUE


# --- cancellation ------------------------------------------------------------


async def test_draft_and_sent_can_be_cancelled(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product)

    cancelled = await service.cancel(auth, purchase_order.id)

    assert cancelled.status is PurchaseOrderStatus.CANCELLED


async def test_partially_received_cannot_be_cancelled(
    db_session, store_factory, product_factory
):
    """Stock physically arrived; cancelling would leave it unexplained."""
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product, quantity="10")
    await service.receive(
        auth,
        purchase_order.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=purchase_order.items[0].id,
                    quantity_received_now=Decimal("2"),
                )
            ]
        ),
    )

    with pytest.raises(InvalidStateTransitionException):
        await service.cancel(auth, purchase_order.id)


async def test_cancelled_purchase_order_cannot_take_a_payment(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    service = PurchaseOrderService(db_session)
    purchase_order = await _sent_po(db_session, auth, store, product)
    await service.cancel(auth, purchase_order.id)

    with pytest.raises(BusinessRuleException):
        await service.record_payment(auth, purchase_order.id, Decimal("5.00"))


async def test_purchase_order_of_another_store_is_not_found(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    product = await product_factory(store_a.id)
    purchase_order = await _sent_po(
        db_session, make_store_auth(user_a, store_a, membership_a), store_a, product
    )

    with pytest.raises(PurchaseOrderNotFoundException):
        await PurchaseOrderService(db_session).get(
            make_store_auth(user_b, store_b, membership_b), purchase_order.id
        )
