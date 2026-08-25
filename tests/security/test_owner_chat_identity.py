"""Identity separation for the owner chat surface.

The customer/store_user split is a security boundary, not a convenience
(ARCHITECTURE.md section 4). The owner chat exists as a parallel surface
precisely so neither token family can reach the other's conversations.
"""

from __future__ import annotations

import uuid

import pytest

from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = [pytest.mark.asyncio, pytest.mark.security]


async def _owner_session_id(app_client, headers) -> str:
    response = await app_client.post("/api/v1/owner-chat/sessions", headers=headers)
    assert response.status_code == 201
    return response.json()["data"]["id"]


async def _customer_session_id(app_client, headers) -> str:
    response = await app_client.post("/api/v1/chat/sessions", headers=headers)
    assert response.status_code == 201
    return response.json()["data"]["id"]


async def test_customer_token_rejected_on_every_owner_chat_route(
    app_client, customer_factory, store_factory
):
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)
    owner_user, store, membership = await store_factory()
    session_id = await _owner_session_id(
        app_client, store_auth_headers(owner_user, store, membership)
    )

    calls = [
        ("post", "/api/v1/owner-chat/sessions", None),
        ("get", "/api/v1/owner-chat/sessions", None),
        ("get", f"/api/v1/owner-chat/sessions/{session_id}", None),
        (
            "post",
            f"/api/v1/owner-chat/sessions/{session_id}/messages",
            {"content": "let me in"},
        ),
        ("get", f"/api/v1/owner-chat/sessions/{session_id}/messages", None),
        (
            "post",
            f"/api/v1/owner-chat/sessions/{session_id}/ask",
            {"content": "let me in"},
        ),
        ("post", f"/api/v1/owner-chat/sessions/{session_id}/end", None),
    ]
    for method, path, payload in calls:
        kwargs = {"headers": headers}
        if payload is not None:
            kwargs["json"] = payload
        response = await getattr(app_client, method)(path, **kwargs)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_store_token_rejected_on_every_customer_chat_route(
    app_client, store_factory, customer_factory
):
    """The mirror direction: a store token cannot reach customer chat."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    customer_user, customer = await customer_factory()
    session_id = await _customer_session_id(
        app_client, customer_auth_headers(customer_user, customer)
    )

    calls = [
        ("post", "/api/v1/chat/sessions", None),
        ("get", "/api/v1/chat/sessions", None),
        ("get", f"/api/v1/chat/sessions/{session_id}", None),
        (
            "post",
            f"/api/v1/chat/sessions/{session_id}/messages",
            {"content": "let me in"},
        ),
        (
            "post",
            f"/api/v1/chat/sessions/{session_id}/ask",
            {"content": "let me in"},
        ),
    ]
    for method, path, payload in calls:
        kwargs = {"headers": headers}
        if payload is not None:
            kwargs["json"] = payload
        response = await getattr(app_client, method)(path, **kwargs)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "CUSTOMER_CONTEXT_REQUIRED"


async def test_cross_store_owner_chat_session_is_404(app_client, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    session_id = await _owner_session_id(
        app_client, store_auth_headers(user_a, store_a, membership_a)
    )

    response = await app_client.get(
        f"/api/v1/owner-chat/sessions/{session_id}",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CHAT_SESSION_NOT_FOUND"


async def test_cross_store_owner_chat_ask_is_404(app_client, store_factory):
    """Another store must not be able to run the agent against a session it
    cannot see — that agent reads the session owner's business data."""
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    session_id = await _owner_session_id(
        app_client, store_auth_headers(user_a, store_a, membership_a)
    )

    response = await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/ask",
        headers=store_auth_headers(user_b, store_b, membership_b),
        json={"content": "what is their revenue?"},
    )

    assert response.status_code == 404


async def test_owner_chat_messages_never_leak_across_stores(
    app_client, store_factory
):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    headers_a = store_auth_headers(user_a, store_a, membership_a)
    session_id = await _owner_session_id(app_client, headers_a)
    await app_client.post(
        f"/api/v1/owner-chat/sessions/{session_id}/messages",
        headers=headers_a,
        json={"content": "our secret revenue question"},
    )

    listed = await app_client.get(
        "/api/v1/owner-chat/sessions",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )

    assert listed.json()["data"]["total"] == 0

    messages = await app_client.get(
        f"/api/v1/owner-chat/sessions/{session_id}/messages",
        headers=store_auth_headers(user_b, store_b, membership_b),
    )
    assert messages.status_code == 404


async def test_unknown_owner_session_id_is_404_not_403(app_client, store_factory):
    """404 rather than 403: confirming existence would be an enumeration oracle."""
    user, store, membership = await store_factory()

    response = await app_client.post(
        f"/api/v1/owner-chat/sessions/{uuid.uuid4()}/messages",
        headers=store_auth_headers(user, store, membership),
        json={"content": "hi"},
    )

    assert response.status_code == 404
