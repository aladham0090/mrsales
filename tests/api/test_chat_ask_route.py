"""AI gateway over the real HTTP layer + real Postgres.

The app's default LLM_PROVIDER is "mock" (see .env), so this exercises the
full stack — route -> AIGateway -> MockLLMProvider's default keyword router
-> ToolRegistry -> real service/DB calls -> persisted reply — with no
network dependency.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.conftest import customer_auth_headers

pytestmark = pytest.mark.asyncio


async def test_ask_agent_over_http_returns_a_reply(app_client, customer_factory):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    started = await app_client.post("/api/v1/chat/sessions", headers=headers)
    session_id = started.json()["data"]["id"]

    asked = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/ask",
        headers=headers,
        json={"content": "hello there"},
    )
    assert asked.status_code == 200
    reply = asked.json()["data"]["reply"]
    assert isinstance(reply, str) and len(reply) > 0

    messages = await app_client.get(
        f"/api/v1/chat/sessions/{session_id}/messages", headers=headers
    )
    body = messages.json()["data"]
    assert len(body) == 2
    assert body[0]["sender_type"] == "CUSTOMER"
    assert body[1]["sender_type"] == "AI_AGENT"


async def test_ask_agent_can_trigger_a_tool_search_via_default_router(
    app_client, store_factory, product_factory, customer_factory
):
    _, store, _ = await store_factory()
    await product_factory(store.id, name="Trail Backpack", price=Decimal("80.00"))
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    started = await app_client.post("/api/v1/chat/sessions", headers=headers)
    session_id = started.json()["data"]["id"]

    asked = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/ask",
        headers=headers,
        json={"content": "I'm looking for a backpack"},
    )
    assert asked.status_code == 200
    products = asked.json()["data"]["products"]
    assert products is not None
    assert any(p["name"] == "Trail Backpack" for p in products)


async def test_ask_agent_without_token_is_401(app_client):
    response = await app_client.post(
        "/api/v1/chat/sessions/00000000-0000-0000-0000-000000000000/ask",
        json={"content": "hi"},
    )
    assert response.status_code == 401


async def test_ask_agent_on_another_customers_session_is_404(
    app_client, customer_factory
):
    owner_user, owner_customer = await customer_factory()
    other_user, other_customer = await customer_factory()

    started = await app_client.post(
        "/api/v1/chat/sessions", headers=customer_auth_headers(owner_user, owner_customer)
    )
    session_id = started.json()["data"]["id"]

    response = await app_client.post(
        f"/api/v1/chat/sessions/{session_id}/ask",
        headers=customer_auth_headers(other_user, other_customer),
        json={"content": "hi"},
    )
    assert response.status_code == 404
