"""POS order routes over the real HTTP layer + real Postgres (V1.0.0.4).

Focus: auth gating (role before tier), the create workflow's per-method
responses (cash completes, card pending, wallet number echoed), the receipt
and cash-summary endpoints, and void.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_pos_requires_a_store_session(app_client, customer_factory):
    user, customer = await customer_factory()
    r = await app_client.get(
        "/api/v1/stores/me/pos-orders", headers=customer_auth_headers(user, customer)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_free_tier_store_is_blocked_from_pos(app_client, store_factory):
    # employees have POS_ORDER_CREATE, so use an employee with no subscription:
    # the tier check should still bite (role passes, tier fails).
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    r = await app_client.get(
        "/api/v1/stores/me/pos-orders",
        headers=store_auth_headers(user, store, membership),
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "SUBSCRIPTION_REQUIRED"
    assert r.json()["error"]["details"]["feature"] == "pos_orders"


async def test_employee_on_paid_plan_can_ring_up_a_cash_sale(
    app_client, store_factory, paid_subscription_factory, product_factory
):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    pid = str((await product_factory(store.id, name="Widget", price=Decimal("250.00"), stock_quantity=Decimal("10"))).id)

    r = await app_client.post(
        "/api/v1/stores/me/pos-orders",
        headers=headers,
        json={
            "items": [{"product_id": pid, "quantity": 2}],
            "payment_method": "CASH",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()["data"]
    assert data["order"]["status"] == "COMPLETED"
    assert data["order"]["receipt_number"] == 1
    assert data["order"]["total"] == "500.00"
    assert data["pending_reason"] is None
    assert data["wallet_number"] is None


async def test_card_sale_is_pending_and_wallet_echoes_the_number(
    app_client, store_factory, paid_subscription_factory, product_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    pid = str((await product_factory(store.id, name="Widget", price=Decimal("100.00"), stock_quantity=Decimal("10"))).id)

    card = await app_client.post(
        "/api/v1/stores/me/pos-orders",
        headers=headers,
        json={
            "items": [{"product_id": pid, "quantity": 1}],
            "payment_method": "CARD",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert card.status_code == 201
    assert card.json()["data"]["order"]["status"] == "PENDING"
    assert card.json()["data"]["pending_reason"] == "card_payment"

    wallet = await app_client.post(
        "/api/v1/stores/me/pos-orders",
        headers=headers,
        json={
            "items": [{"product_id": pid, "quantity": 1}],
            "payment_method": "WALLET_INSTAPAY",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert wallet.status_code == 201
    assert wallet.json()["data"]["order"]["status"] == "COMPLETED"
    assert wallet.json()["data"]["wallet_number"] == "01018606778"


async def test_receipt_and_summary_and_void_round_trip(
    app_client, store_factory, paid_subscription_factory, product_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    headers = store_auth_headers(user, store, membership)
    pid = str((await product_factory(store.id, name="Lamp", price=Decimal("300.00"), stock_quantity=Decimal("20"))).id)

    sale = await app_client.post(
        "/api/v1/stores/me/pos-orders",
        headers=headers,
        json={
            "items": [{"product_id": pid, "quantity": 2}],
            "payment_method": "CASH",
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    oid = sale.json()["data"]["order"]["id"]

    receipt = await app_client.get(
        f"/api/v1/stores/me/pos-orders/{oid}/receipt", headers=headers
    )
    assert receipt.status_code == 200
    rec = receipt.json()["data"]
    assert rec["receipt_number"] == 1
    assert rec["lines"][0]["name"] == "Lamp"
    assert rec["total"] == "600.00"

    summary = await app_client.get(
        "/api/v1/stores/me/pos-orders/summary", headers=headers
    )
    assert summary.status_code == 200
    assert summary.json()["data"]["pool_balance"] == "600.00"
    assert summary.json()["data"]["completed_orders_today"] == 1

    void = await app_client.post(
        f"/api/v1/stores/me/pos-orders/{oid}/void", headers=headers
    )
    assert void.status_code == 200
    assert void.json()["data"]["status"] == "VOIDED"

    summary2 = await app_client.get(
        "/api/v1/stores/me/pos-orders/summary", headers=headers
    )
    assert summary2.json()["data"]["pool_balance"] == "0.00"


async def test_unknown_pos_order_is_404(
    app_client, store_factory, paid_subscription_factory
):
    user, store, membership = await store_factory()
    await paid_subscription_factory(store.id)
    r = await app_client.get(
        f"/api/v1/stores/me/pos-orders/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "POS_ORDER_NOT_FOUND"
