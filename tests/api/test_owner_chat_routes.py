"""Owner chat routes over the real HTTP layer + real Postgres."""

from __future__ import annotations

import uuid

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio


async def test_owner_chat_session_and_message_round_trip(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    created = await app_client.post("/api/v1/owner-chat/sessions", headers=headers)
    assert created.status_code == 201
    body = created.json()
    assert body["success"] is True
    assert body["data"]["store_id"] == str(store.id)
    session_id = body["data"]["id"]

    sent = await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "How did we do this week?"},
    )
    assert sent.status_code == 201
    assert sent.json()["data"]["sender_type"] == "STORE"

    listed = await app_client.get(
        f"/api/v1/owner-chat/sessions/{session_id}/messages", headers=headers
    )
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1

    sessions = await app_client.get("/api/v1/owner-chat/sessions", headers=headers)
    assert sessions.json()["data"]["total"] == 1

    ended = await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/end", headers=headers
    )
    assert ended.status_code == 200


async def test_ask_returns_an_assistant_reply(app_client, store_factory):
    """LLM_PROVIDER is mock in tests, so this exercises the whole loop."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    created = await app_client.post("/api/v1/owner-chat/sessions", headers=headers)
    session_id = created.json()["data"]["id"]

    response = await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/ask",
        headers=headers,
        json={"content": "Hello"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert isinstance(body["data"]["reply"], str)
    assert body["data"]["reply"]


async def test_ask_persists_both_sides_of_the_exchange(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    created = await app_client.post("/api/v1/owner-chat/sessions", headers=headers)
    session_id = created.json()["data"]["id"]

    await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/ask",
        headers=headers,
        json={"content": "Hello"},
    )

    messages = await app_client.get(
        f"/api/v1/owner-chat/sessions/{session_id}/messages", headers=headers
    )
    senders = [m["sender_type"] for m in messages.json()["data"]]
    assert senders == ["STORE", "AI_AGENT"]


async def test_unknown_session_is_404(app_client, store_factory):
    user, store, membership = await store_factory()

    response = await app_client.get(
        f"/api/v1/owner-chat/sessions/{uuid.uuid4()}",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CHAT_SESSION_NOT_FOUND"


async def test_owner_chat_without_a_token_is_401(app_client):
    response = await app_client.post("/api/v1/owner-chat/sessions")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "MISSING_CREDENTIALS"


async def test_employee_cannot_use_owner_chat(app_client, store_factory):
    """The assistant relays reporting figures, so it needs `report:read`."""
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)

    response = await app_client.post(
        "/api/v1/owner-chat/sessions",
        headers=store_auth_headers(user, store, membership),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_message_payload_rejects_unknown_fields(app_client, store_factory):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    created = await app_client.post("/api/v1/owner-chat/sessions", headers=headers)
    session_id = created.json()["data"]["id"]

    response = await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/messages",
        headers=headers,
        json={"content": "hi", "store_id": str(uuid.uuid4())},
    )

    assert response.status_code == 422


async def test_customer_token_rejected_on_owner_chat(app_client, customer_factory):
    user, customer = await customer_factory()

    response = await app_client.post(
        "/api/v1/owner-chat/sessions", headers=customer_auth_headers(user, customer)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"
