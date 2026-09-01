"""Delivery dispatch routes over the real HTTP layer + real Postgres
(V1.0.0.5).

Focus: a customer placing a delivery order makes the dispatch appear on the
store's queue; a delivery-agent token can see the queue and claim; an
employee without `delivery_dispatch:handle` is denied; a customer token is
rejected for store context.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import (
    customer_auth_headers,
    store_auth_headers,
)

pytestmark = pytest.mark.asyncio

_BASE = "/api/v1/stores/me/dispatches"


async def _place_delivery_order(app_client, store, product, customer_headers):
    r = await app_client.post(
        "/api/v1/orders",
        headers=customer_headers,
        json={
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 1}],
            "delivery_requested": True,
            "shipping_address": "9 Nile Ave, Cairo",
            "idempotency_key": uuid.uuid4().hex,
        },
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]


async def test_customer_token_is_rejected_for_the_dispatch_board(
    app_client, customer_factory
):
    user, customer = await customer_factory()
    r = await app_client.get(
        f"{_BASE}/queue", headers=customer_auth_headers(user, customer)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_employee_without_the_permission_is_denied(
    app_client, store_factory
):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    r = await app_client.get(
        f"{_BASE}/queue", headers=store_auth_headers(user, store, membership)
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_delivery_agent_sees_queue_and_claims_a_delivery(
    app_client,
    store_factory,
    add_store_member,
    product_factory,
    customer_factory,
):
    _, store, _ = await store_factory(
        delivery_enabled=True, delivery_fee=Decimal("15.00")
    )
    product = await product_factory(
        store.id, name="Box", price=Decimal("120.00"), stock_quantity=Decimal("10")
    )
    cust_user, customer = await customer_factory()
    await _place_delivery_order(
        app_client, store, product, customer_auth_headers(cust_user, customer)
    )

    agent_user, agent = await add_store_member(
        store.id, Role.STORE_DELIVERY_AGENT
    )
    agent_headers = store_auth_headers(agent_user, store, agent)

    # The queue shows the new PENDING dispatch.
    r = await app_client.get(f"{_BASE}/queue", headers=agent_headers)
    assert r.status_code == 200
    queue = r.json()["data"]
    assert len(queue) == 1
    dispatch_id = queue[0]["dispatch"]["id"]
    assert queue[0]["dispatch"]["status"] == "PENDING"
    assert queue[0]["order"]["shipping_address"] == "9 Nile Ave, Cairo"

    # Claim it.
    r = await app_client.post(
        f"{_BASE}/{dispatch_id}/claim", headers=agent_headers
    )
    assert r.status_code == 200
    assert r.json()["data"]["dispatch"]["status"] == "CLAIMED"

    # It now shows under "mine".
    r = await app_client.get(f"{_BASE}/mine", headers=agent_headers)
    assert r.status_code == 200
    assert any(
        d["dispatch"]["id"] == dispatch_id for d in r.json()["data"]
    )

    # Advance to picked up, then delivered.
    r = await app_client.post(
        f"{_BASE}/{dispatch_id}/advance",
        headers=agent_headers,
        json={"to_status": "PICKED_UP"},
    )
    assert r.status_code == 200
    r = await app_client.post(
        f"{_BASE}/{dispatch_id}/advance",
        headers=agent_headers,
        json={"to_status": "DELIVERED"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["dispatch"]["status"] == "DELIVERED"


async def test_a_second_agent_cannot_claim_an_already_claimed_delivery(
    app_client,
    store_factory,
    add_store_member,
    product_factory,
    customer_factory,
):
    _, store, _ = await store_factory(
        delivery_enabled=True, delivery_fee=Decimal("15.00")
    )
    product = await product_factory(
        store.id, name="Box", price=Decimal("120.00"), stock_quantity=Decimal("10")
    )
    cust_user, customer = await customer_factory()
    await _place_delivery_order(
        app_client, store, product, customer_auth_headers(cust_user, customer)
    )

    a1_user, a1 = await add_store_member(store.id, Role.STORE_DELIVERY_AGENT)
    a2_user, a2 = await add_store_member(store.id, Role.STORE_DELIVERY_AGENT)

    r = await app_client.get(
        f"{_BASE}/queue", headers=store_auth_headers(a1_user, store, a1)
    )
    dispatch_id = r.json()["data"][0]["dispatch"]["id"]

    r = await app_client.post(
        f"{_BASE}/{dispatch_id}/claim",
        headers=store_auth_headers(a1_user, store, a1),
    )
    assert r.status_code == 200

    r = await app_client.post(
        f"{_BASE}/{dispatch_id}/claim",
        headers=store_auth_headers(a2_user, store, a2),
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "DISPATCH_ALREADY_CLAIMED"
