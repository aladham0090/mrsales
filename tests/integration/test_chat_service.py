"""Phase 8: ChatService against the real database.

Covers ARCHITECTURE.md section 14: server-enforced expiry (never frontend-
trusted), the sliding inactivity window, and the customer-scoped access
pattern (no route ever fetches a session by bare id).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.enums import ChatSessionStatus, SenderType
from app.core.exceptions import SessionExpiredException, SessionNotFoundException
from app.services.chat_service import ChatService
from tests.conftest import make_customer_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_start_session_sets_active_status_and_expiry_in_the_future(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)

    session = await service.start_session(auth)
    assert session.status == ChatSessionStatus.ACTIVE
    assert session.expires_at > datetime.now(timezone.utc)


async def test_sending_a_message_slides_the_expiry_window_forward(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)

    session = await service.start_session(auth)
    original_expiry = session.expires_at

    message = await service.post_customer_message(
        auth, session.id, content="Hello, looking for a laptop"
    )
    assert message.sender_type == SenderType.CUSTOMER
    assert message.content == "Hello, looking for a laptop"

    refreshed = await service.get_own_session(auth, session.id)
    assert refreshed.expires_at > original_expiry


async def test_reading_a_stale_active_session_transitions_it_to_expired(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)

    session = await service.start_session(auth)
    # Simulate the inactivity window having elapsed.
    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    with pytest.raises(SessionExpiredException):
        await service.get_own_session(auth, session.id)

    # The transition itself is persisted, not just raised in-memory.
    await db_session.refresh(session)
    assert session.status == ChatSessionStatus.EXPIRED
    assert session.ended_at is not None


async def test_sending_a_message_to_an_expired_session_is_rejected(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)

    session = await service.start_session(auth)
    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    with pytest.raises(SessionExpiredException):
        await service.post_customer_message(auth, session.id, content="Still there?")


async def test_customer_cannot_read_another_customers_session(
    db_session, customer_factory
):
    owner_user, owner_customer = await customer_factory()
    other_user, other_customer = await customer_factory()
    service = ChatService(db_session)

    session = await service.start_session(make_customer_auth(owner_user, owner_customer))

    with pytest.raises(SessionNotFoundException):
        await service.get_own_session(
            make_customer_auth(other_user, other_customer), session.id
        )


async def test_end_session_persists_the_requested_terminal_status(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)

    session = await service.start_session(auth)
    await service.end_own_session(auth, session.id, status=ChatSessionStatus.ABANDONED)

    with pytest.raises(SessionExpiredException):
        # No longer ACTIVE, so the normal read path rejects it as unusable.
        await service.get_own_session(auth, session.id)


async def test_select_store_requires_an_active_store(
    db_session, customer_factory, store_factory
):
    from app.core.enums import StoreStatus
    from app.core.exceptions import StoreNotFoundException

    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)
    session = await service.start_session(auth)

    _, inactive_store, _ = await store_factory(status=StoreStatus.SUSPENDED, is_active=False)
    with pytest.raises(StoreNotFoundException):
        await service.select_store(auth, session.id, inactive_store.id)

    _, active_store, _ = await store_factory()
    await service.select_store(auth, session.id, active_store.id)
    refreshed = await service.get_own_session(auth, session.id)
    assert refreshed.selected_store_id == active_store.id


async def test_agent_message_is_recorded_with_ai_agent_sender_type(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)
    session = await service.start_session(auth)

    message = await service.post_agent_message(
        session.id, content="We have three laptops in stock."
    )
    assert message.sender_type == SenderType.AI_AGENT

    messages = await service.list_messages(auth, session.id)
    assert len(messages) == 1
    assert messages[0].id == message.id


async def test_list_messages_returns_customer_and_agent_messages_in_order(
    db_session, customer_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    service = ChatService(db_session)
    session = await service.start_session(auth)

    await service.post_customer_message(auth, session.id, content="Hi")
    await service.post_agent_message(session.id, content="Hello! How can I help?")
    await service.post_customer_message(auth, session.id, content="Looking for shoes")

    messages = await service.list_messages(auth, session.id)
    assert [m.sender_type for m in messages] == [
        SenderType.CUSTOMER,
        SenderType.AI_AGENT,
        SenderType.CUSTOMER,
    ]
