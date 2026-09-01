"""Phase 8: SubscriptionService and ReportService against the real database."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.enums import OrderStatus, SubscriptionStatus
from app.core.exceptions import BusinessRuleException
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.order_service import OrderService
from app.services.report_service import ReportService
from app.services.subscription_service import (
    SubscriptionPlanNotFoundException,
    SubscriptionService,
)
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


# --- SubscriptionService -----------------------------------------------


async def test_subscribe_to_a_plan_by_code(db_session, store_factory, subscription_plan_factory):
    user, store, membership = await store_factory()
    plan = await subscription_plan_factory(code="pro", price=Decimal("500.00"))
    auth = make_store_auth(user, store, membership)
    service = SubscriptionService(db_session)

    subscription = await service.subscribe(auth, "pro")
    assert subscription.plan_id == plan.id
    assert subscription.status == SubscriptionStatus.TRIALING

    current = await service.get_current_for_own_store(auth)
    assert current is not None
    assert current.id == subscription.id


async def test_subscribe_to_unknown_plan_code_is_not_found(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = SubscriptionService(db_session)

    with pytest.raises(SubscriptionPlanNotFoundException):
        await service.subscribe(auth, "does-not-exist")


async def test_cannot_subscribe_twice_while_one_is_live(
    db_session, store_factory, subscription_plan_factory
):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="pro")
    await subscription_plan_factory(code="premium")
    auth = make_store_auth(user, store, membership)
    service = SubscriptionService(db_session)

    await service.subscribe(auth, "pro")
    with pytest.raises(BusinessRuleException):
        await service.subscribe(auth, "premium")


async def test_cancel_then_resubscribe_is_allowed(
    db_session, store_factory, subscription_plan_factory
):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="pro")
    auth = make_store_auth(user, store, membership)
    service = SubscriptionService(db_session)

    first = await service.subscribe(auth, "pro")
    cancelled = await service.cancel_own_subscription(auth, first.id)
    assert cancelled.status == SubscriptionStatus.CANCELLED
    assert cancelled.end_at is not None

    second = await service.subscribe(auth, "pro")
    assert second.id != first.id


async def test_inactive_plan_is_not_offered(db_session, store_factory, subscription_plan_factory):
    user, store, membership = await store_factory()
    await subscription_plan_factory(code="retired", is_active=False)
    auth = make_store_auth(user, store, membership)
    service = SubscriptionService(db_session)

    with pytest.raises(SubscriptionPlanNotFoundException):
        await service.subscribe(auth, "retired")


# --- ReportService -------------------------------------------------------


async def _place_order(db_session, store, product, customer_factory, *, quantity: int = 1):
    user, customer = await customer_factory()
    order = await OrderService(db_session).create_order(
        make_customer_auth(user, customer),
        OrderCreateRequest(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=quantity)],
            idempotency_key=f"report-test-{user.id}",
        ),
    )
    return order


async def test_sales_dashboard_reflects_confirmed_orders(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("40.00"))
    order = await _place_order(db_session, store, product, customer_factory, quantity=2)

    order_service = OrderService(db_session)
    store_auth = make_store_auth(user, store, membership)
    await order_service.update_status_as_store(store_auth, order.id, OrderStatus.CONFIRMED)

    report = ReportService(db_session)
    dashboard = await report.sales_dashboard(store_auth)

    assert dashboard.summary.order_count == 1
    assert dashboard.summary.revenue == Decimal("80.00")
    assert dashboard.summary.currency == "EGP"
    assert dashboard.distinct_customers == 1
    assert any(p.product_id == product.id for p in dashboard.top_products)


async def test_sales_dashboard_currency_falls_back_when_no_orders(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)

    report = ReportService(db_session)
    dashboard = await report.sales_dashboard(auth)

    assert dashboard.summary.order_count == 0
    assert dashboard.summary.currency == "EGP"
    # V1.0.0.5: the POS block is always present, zeroed when there are no
    # in-store sales.
    assert dashboard.pos.order_count == 0
    assert dashboard.pos.revenue == Decimal("0")
    assert dashboard.pos.cash_pool_balance == Decimal("0")


async def test_sales_dashboard_includes_pos_sales_separately(
    db_session, store_factory, product_factory
):
    """A cash POS sale shows in `dashboard.pos`, never in `dashboard.summary`
    (customer online orders only); a void reverses it."""
    import uuid as _uuid

    from app.core.enums import PaymentMethod
    from app.schemas.pos_order import PosOrderCreateRequest
    from app.services.pos_order_service import PosOrderService

    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    p = await product_factory(
        store.id, name="Till item", price=Decimal("60.00"),
        stock_quantity=Decimal("50"),
    )
    pos = PosOrderService(db_session)

    def _req(*lines):
        return PosOrderCreateRequest(
            items=[CartLineInput(product_id=pid, quantity=q) for pid, q in lines],
            payment_method=PaymentMethod.CASH,
            idempotency_key=str(_uuid.uuid4()),
        )

    o1, _ = await pos.create(auth, _req((p.id, 2)))   # 120
    o2, _ = await pos.create(auth, _req((p.id, 1)))   # 60
    await pos.void(auth, o2.id)

    dashboard = await ReportService(db_session).sales_dashboard(auth)

    # Online-order summary is untouched by POS activity.
    assert dashboard.summary.order_count == 0
    assert dashboard.summary.revenue == Decimal("0")
    # POS block: one completed sale (o1), one void (o2).
    assert dashboard.pos.order_count == 1
    assert dashboard.pos.revenue == Decimal("120.00")
    assert dashboard.pos.voided_count == 1
    assert dashboard.pos.voided_total == Decimal("60.00")
    # Cash pool = 120 in (o1) + 60 in (o2) - 60 out (void) = 120.
    assert dashboard.pos.cash_pool_balance == Decimal("120.00")


async def test_sales_dashboard_excludes_cancelled_orders_from_revenue(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("40.00"))
    order = await _place_order(db_session, store, product, customer_factory)

    order_service = OrderService(db_session)
    store_auth = make_store_auth(user, store, membership)
    await order_service.update_status_as_store(store_auth, order.id, OrderStatus.CANCELLED)

    report = ReportService(db_session)
    dashboard = await report.sales_dashboard(store_auth)

    assert dashboard.summary.order_count == 0
    assert dashboard.summary.revenue == Decimal("0")
    assert dashboard.top_products == []
    # The order still shows up in the status breakdown, which is unfiltered.
    assert any(
        entry.status == OrderStatus.CANCELLED and entry.order_count == 1
        for entry in dashboard.status_breakdown
    )


async def test_sales_dashboard_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory, customer_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    product_a = await product_factory(store_a.id, price=Decimal("10.00"))
    product_b = await product_factory(store_b.id, price=Decimal("999.00"))

    order_a = await _place_order(db_session, store_a, product_a, customer_factory)
    await _place_order(db_session, store_b, product_b, customer_factory)

    order_service = OrderService(db_session)
    auth_a = make_store_auth(user_a, store_a, membership_a)
    await order_service.update_status_as_store(auth_a, order_a.id, OrderStatus.CONFIRMED)

    report = ReportService(db_session)
    dashboard = await report.sales_dashboard(auth_a)
    assert dashboard.summary.revenue == Decimal("10.00")


# --- ReportService.revenue_timeseries -------------------------------------


async def test_revenue_timeseries_gap_fills_days_with_no_orders(
    db_session, store_factory, product_factory, customer_factory
):
    from datetime import datetime, timedelta, timezone

    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("25.00"))
    order = await _place_order(db_session, store, product, customer_factory)

    order_service = OrderService(db_session)
    auth = make_store_auth(user, store, membership)
    await order_service.update_status_as_store(auth, order.id, OrderStatus.CONFIRMED)

    report = ReportService(db_session)
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=2)
    series = await report.revenue_timeseries(auth, start=start, end=end)

    assert len(series.points) == 3  # start day, middle day, end day
    total_revenue = sum(p.revenue for p in series.points)
    total_orders = sum(p.order_count for p in series.points)
    assert total_revenue == Decimal("25.00")
    assert total_orders == 1
    # every point exists even though only one day has real data
    assert all(p.date for p in series.points)


async def test_revenue_timeseries_defaults_to_trailing_30_days(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    report = ReportService(db_session)

    series = await report.revenue_timeseries(auth)
    assert len(series.points) == 31  # inclusive of both endpoints
    assert all(p.revenue == 0 and p.order_count == 0 for p in series.points)


# --- ReportService.export_orders_csv --------------------------------------


async def test_export_orders_csv_contains_one_row_per_item(
    db_session, store_factory, product_factory, customer_factory
):
    user, store, membership = await store_factory()
    product = await product_factory(store.id, price=Decimal("15.00"))
    order = await _place_order(db_session, store, product, customer_factory, quantity=3)

    order_service = OrderService(db_session)
    auth = make_store_auth(user, store, membership)
    await order_service.update_status_as_store(auth, order.id, OrderStatus.CONFIRMED)

    report = ReportService(db_session)
    csv_text = await report.export_orders_csv(auth)

    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("order_id,created_at,status")
    assert len(lines) == 2  # header + one item row
    assert str(order.id) in lines[1]
    assert product.name in lines[1]
    assert "3" in lines[1]


async def test_export_orders_csv_is_scoped_to_the_callers_store(
    db_session, store_factory, product_factory, customer_factory
):
    user_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    product_a = await product_factory(store_a.id, price=Decimal("5.00"))
    product_b = await product_factory(store_b.id, price=Decimal("5.00"))

    await _place_order(db_session, store_a, product_a, customer_factory)
    order_b = await _place_order(db_session, store_b, product_b, customer_factory)

    report = ReportService(db_session)
    auth_a = make_store_auth(user_a, store_a, membership_a)
    csv_text = await report.export_orders_csv(auth_a)

    assert str(order_b.id) not in csv_text
