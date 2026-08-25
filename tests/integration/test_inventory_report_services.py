"""Inventory and supplier reporting against the real database.

These aggregates are the single implementation behind both the dashboard
button and the AI tools, so what is asserted here is what the AI will report.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.enums import (
    OrderStatus,
    PurchaseOrderPaymentStatus,
    StockMovementReason,
)
from app.core.exceptions import ProductNotFoundException, SupplierNotFoundException
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderLineInput,
    PurchaseOrderReceiveLineInput,
    PurchaseOrderReceiveRequest,
)
from app.schemas.supplier import ProductSupplierLinkRequest, SupplierCreateRequest
from app.services.inventory_report_service import InventoryReportService
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.purchase_order_service import PurchaseOrderService
from app.services.supplier_report_service import SupplierReportService
from app.services.supplier_service import SupplierService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


# --- inventory dashboard -----------------------------------------------------


async def test_dashboard_counts_out_of_stock_low_stock_and_reorder(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    await product_factory(store.id, name="Empty", stock_quantity=Decimal("0"))
    await product_factory(
        store.id,
        name="Low",
        stock_quantity=Decimal("2"),
        low_stock_threshold=Decimal("5"),
    )
    await product_factory(
        store.id,
        name="Reorder",
        stock_quantity=Decimal("3"),
        reorder_point=Decimal("10"),
    )
    await product_factory(store.id, name="Healthy", stock_quantity=Decimal("500"))

    dashboard = await InventoryReportService(db_session).dashboard(auth)

    assert dashboard.summary.tracked_products == 4
    assert dashboard.summary.total_units == Decimal("505.000")
    assert dashboard.summary.out_of_stock_count == 1
    assert dashboard.summary.low_stock_count == 1
    assert dashboard.summary.reorder_count == 1
    names = {entry.product_name for entry in dashboard.attention_products}
    assert names == {"Empty", "Low", "Reorder"}


async def test_dashboard_excludes_untracked_products_from_totals(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    await product_factory(store.id, stock_quantity=Decimal("10"))
    await product_factory(
        store.id, stock_quantity=Decimal("0"), track_inventory=False
    )

    dashboard = await InventoryReportService(db_session).dashboard(auth)

    assert dashboard.summary.tracked_products == 1
    assert dashboard.summary.out_of_stock_count == 0


async def test_stock_value_uses_supplier_cost_not_sell_price(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(
        store.id, price=Decimal("100.00"), stock_quantity=Decimal("4")
    )
    supplier = await SupplierService(db_session).create(
        auth, SupplierCreateRequest(name="Acme")
    )
    await SupplierService(db_session).link_product(
        auth,
        supplier.id,
        ProductSupplierLinkRequest(
            product_id=product.id, cost_price=Decimal("25.00")
        ),
    )

    dashboard = await InventoryReportService(db_session).dashboard(auth)

    assert dashboard.summary.stock_value == Decimal("100.000")


async def test_dashboard_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    await product_factory(store_b.id, stock_quantity=Decimal("999"))

    dashboard = await InventoryReportService(db_session).dashboard(
        make_store_auth(user_a, store_a, membership_a)
    )

    assert dashboard.summary.tracked_products == 0
    assert dashboard.summary.total_units == Decimal("0")


# --- units sold --------------------------------------------------------------


async def test_units_sold_counts_only_revenue_bearing_orders(
    db_session, store_factory, product_factory, customer_factory
):
    """A cancelled order sold nothing; a confirmed one did. PENDING is not a
    revenue status either, matching ReportService's existing rule."""
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("100"))
    user, customer = await customer_factory()
    customer_auth = make_customer_auth(user, customer)
    order_service = OrderService(db_session)

    cancelled = await order_service.create_order(
        customer_auth,
        OrderCreateRequest(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=3)],
            idempotency_key=uuid.uuid4().hex,
        ),
    )
    await order_service.cancel_own_order(customer_auth, cancelled.id)

    counted = await order_service.create_order(
        customer_auth,
        OrderCreateRequest(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=5)],
            idempotency_key=uuid.uuid4().hex,
        ),
    )
    await order_service.update_status_as_store(
        store_auth, counted.id, OrderStatus.CONFIRMED
    )

    result = await InventoryReportService(db_session).units_sold_for_product(
        store_auth, product.id
    )

    assert result.units_sold == 5
    assert result.order_count == 1
    assert result.product_id == product.id
    assert result.product_name == product.name


async def test_units_sold_rejects_another_stores_product(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    foreign = await product_factory(store_b.id)

    with pytest.raises(ProductNotFoundException):
        await InventoryReportService(db_session).units_sold_for_product(
            make_store_auth(user_a, store_a, membership_a), foreign.id
        )


# --- movement history --------------------------------------------------------


async def test_movement_history_totals_net_out_by_reason(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    inventory = InventoryService(db_session)
    await inventory.manual_adjustment(auth, product.id, Decimal("10"))
    await inventory.manual_adjustment(auth, product.id, Decimal("6"))

    history = await InventoryReportService(db_session).movement_history(
        auth, product.id
    )

    assert history.current_quantity == Decimal("6.000")
    totals = {t.reason: t for t in history.totals_by_reason}
    assert totals[StockMovementReason.MANUAL_ADJUSTMENT].net_quantity == Decimal(
        "6.000"
    )
    assert totals[StockMovementReason.MANUAL_ADJUSTMENT].movement_count == 2
    assert len(history.movements) == 2


# --- supplier spend ----------------------------------------------------------


async def _po_with_payment(db_session, auth, store, product, *, paid: str | None):
    supplier = await SupplierService(db_session).create(
        auth, SupplierCreateRequest(name=f"S-{uuid.uuid4().hex[:6]}")
    )
    service = PurchaseOrderService(db_session)
    purchase_order = await service.create_draft(
        auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal("10"),
                    unit_cost=Decimal("10.00"),
                )
            ],
            due_date=date.today() - timedelta(days=2),
        ),
    )
    purchase_order = await service.send(auth, purchase_order.id)
    if paid is not None:
        purchase_order = await service.record_payment(
            auth, purchase_order.id, Decimal(paid)
        )
    return supplier, purchase_order


async def test_spend_summary_totals_and_outstanding(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    supplier, purchase_order = await _po_with_payment(
        db_session, auth, store, product, paid="40.00"
    )

    summary = await SupplierReportService(db_session).spend_summary(auth)

    assert summary.purchase_order_count == 1
    assert summary.total_cost == Decimal("100.00")
    assert summary.amount_paid == Decimal("40.00")
    assert summary.remaining_amount == Decimal("60.00")

    entry = next(e for e in summary.by_supplier if e.supplier_id == supplier.id)
    assert entry.total_cost == Decimal("100.00")

    outstanding = summary.outstanding[0]
    assert outstanding.purchase_order_id == purchase_order.id
    assert outstanding.remaining_amount == Decimal("60.00")
    assert outstanding.is_overdue is True
    assert outstanding.payment_status is PurchaseOrderPaymentStatus.OVERDUE


async def test_fully_paid_purchase_order_is_not_outstanding(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    await _po_with_payment(db_session, auth, store, product, paid="100.00")

    summary = await SupplierReportService(db_session).spend_summary(auth)

    assert summary.remaining_amount == Decimal("0.00")
    assert summary.outstanding == []


async def test_cancelled_purchase_orders_are_excluded_from_spend(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    _, purchase_order = await _po_with_payment(
        db_session, auth, store, product, paid=None
    )
    await PurchaseOrderService(db_session).cancel(auth, purchase_order.id)

    summary = await SupplierReportService(db_session).spend_summary(auth)

    assert summary.purchase_order_count == 0
    assert summary.total_cost == Decimal("0")


async def test_spend_summary_rejects_another_stores_supplier(
    db_session, store_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    foreign_supplier = await SupplierService(db_session).create(
        make_store_auth(user_b, store_b, membership_b),
        SupplierCreateRequest(name="Theirs"),
    )

    with pytest.raises(SupplierNotFoundException):
        await SupplierReportService(db_session).spend_summary(
            make_store_auth(user_a, store_a, membership_a),
            supplier_id=foreign_supplier.id,
        )


async def test_spend_summary_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    product_b = await product_factory(store_b.id)
    await _po_with_payment(
        db_session,
        make_store_auth(user_b, store_b, membership_b),
        store_b,
        product_b,
        paid="10.00",
    )

    summary = await SupplierReportService(db_session).spend_summary(
        make_store_auth(user_a, store_a, membership_a)
    )

    assert summary.purchase_order_count == 0
    assert summary.by_supplier == []


# --- CSV exports -------------------------------------------------------------


async def test_inventory_csv_has_one_row_per_product(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    await product_factory(store.id, name="Alpha", stock_quantity=Decimal("3"))
    await product_factory(store.id, name="Beta", stock_quantity=Decimal("0"))

    csv_text = await InventoryReportService(db_session).export_inventory_csv(auth)

    lines = [line for line in csv_text.splitlines() if line]
    assert lines[0].startswith("product_id,product_name,sku,stock_quantity")
    assert len(lines) == 3
    assert "Alpha" in csv_text and "Beta" in csv_text


async def test_inventory_csv_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    await product_factory(store_b.id, name="TheirSecret")

    csv_text = await InventoryReportService(db_session).export_inventory_csv(
        make_store_auth(user_a, store_a, membership_a)
    )

    assert "TheirSecret" not in csv_text


async def test_purchase_order_csv_has_one_row_per_line(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id)
    await _po_with_payment(db_session, auth, store, product, paid="10.00")

    csv_text = await SupplierReportService(db_session).export_purchase_orders_csv(auth)

    lines = [line for line in csv_text.splitlines() if line]
    assert lines[0].startswith("purchase_order_id,po_number,created_at,status")
    assert len(lines) == 2
    assert "PO-000001" in csv_text


async def test_purchase_order_csv_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    product_b = await product_factory(store_b.id, name="TheirProduct")
    await _po_with_payment(
        db_session,
        make_store_auth(user_b, store_b, membership_b),
        store_b,
        product_b,
        paid=None,
    )

    csv_text = await SupplierReportService(db_session).export_purchase_orders_csv(
        make_store_auth(user_a, store_a, membership_a)
    )

    assert "TheirProduct" not in csv_text


async def test_received_purchase_order_shows_in_inventory_and_spend(
    db_session, store_factory, product_factory
):
    """The button path end to end: receiving raises stock and the dashboards
    both reflect it from the same underlying data."""
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    product = await product_factory(store.id, stock_quantity=Decimal("0"))
    _, purchase_order = await _po_with_payment(
        db_session, auth, store, product, paid=None
    )
    await PurchaseOrderService(db_session).receive(
        auth,
        purchase_order.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=purchase_order.items[0].id,
                    quantity_received_now=Decimal("10"),
                )
            ]
        ),
    )

    dashboard = await InventoryReportService(db_session).dashboard(auth)
    spend = await SupplierReportService(db_session).spend_summary(auth)

    assert dashboard.summary.total_units == Decimal("10.000")
    assert spend.total_cost == Decimal("100.00")
    assert spend.remaining_amount == Decimal("100.00")
