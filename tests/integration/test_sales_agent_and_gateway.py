"""SalesAgent orchestration loop and AIGateway, against the real database.

Uses MockLLMProvider with a fixed script — the whole agent loop is testable
with no network and no API key (ARCHITECTURE.md section 23).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.ai.gateway import AIGateway
from app.ai.providers.base import LLMResponse, LLMRole, ToolCallRequest
from app.ai.providers.mock import MockLLMProvider
from app.ai.rate_limiter import AIRateLimiter
from app.ai.registry import ToolRegistry
from app.ai.sales_agent import SalesAgent
from app.ai.tools.base import ToolContext
from app.core.enums import SenderType
from app.core.exceptions import RateLimitException
from app.services.chat_service import ChatService
from tests.conftest import make_customer_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _make_ctx(db_session, customer_factory, chat_session_factory):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)
    return ToolContext(session=db_session, auth=auth, chat_session_id=chat_session.id)


# --- SalesAgent loop ------------------------------------------------------


async def test_agent_returns_plain_reply_with_no_tool_calls(
    db_session, customer_factory, chat_session_factory
):
    ctx = await _make_ctx(db_session, customer_factory, chat_session_factory)
    provider = MockLLMProvider(
        script=[LLMResponse(content="Hi! How can I help you shop today?")]
    )
    agent = SalesAgent(provider, ToolRegistry())

    reply = await agent.respond(ctx, history=[], new_message="hello")
    assert reply.text == "Hi! How can I help you shop today?"
    assert reply.products == []
    assert len(provider.calls) == 1


async def test_agent_executes_a_tool_call_then_returns_final_reply(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store, _ = await store_factory()
    await product_factory(store.id, name="Running Shoes", price=Decimal("60.00"))
    ctx = await _make_ctx(db_session, customer_factory, chat_session_factory)

    provider = MockLLMProvider(
        script=[
            LLMResponse(
                content=None,
                tool_calls=(
                    ToolCallRequest(
                        id="call-1",
                        name="search_products",
                        arguments={"query": "shoes"},
                    ),
                ),
            ),
            LLMResponse(content="We have Running Shoes for $60.00 — want details?"),
        ]
    )
    agent = SalesAgent(provider, ToolRegistry())

    reply = await agent.respond(
        ctx, history=[], new_message="Do you have running shoes?"
    )
    assert "Running Shoes" in reply.text
    assert len(reply.products) == 1
    assert reply.products[0]["name"] == "Running Shoes"
    assert len(provider.calls) == 2
    # Second call's message history includes a TOOL-role message with the result.
    second_call_messages = provider.calls[1]["messages"]
    assert any(m.role == LLMRole.TOOL for m in second_call_messages)


async def test_agent_stops_after_max_iterations_without_crashing(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    """A provider that never stops calling tools must not loop forever or
    crash — the agent gives up gracefully at llm_max_tool_iterations."""
    _, store, _ = await store_factory()
    await product_factory(store.id)
    ctx = await _make_ctx(db_session, customer_factory, chat_session_factory)

    infinite_tool_call = LLMResponse(
        content=None,
        tool_calls=(
            ToolCallRequest(id="call-x", name="search_products", arguments={}),
        ),
    )
    # More scripted responses than the iteration budget allows.
    provider = MockLLMProvider(script=[infinite_tool_call] * 20)
    agent = SalesAgent(provider, ToolRegistry())

    reply = await agent.respond(ctx, history=[], new_message="anything")
    assert isinstance(reply.text, str) and len(reply.text) > 0


async def test_agent_includes_prior_history_in_the_prompt(
    db_session, customer_factory, chat_session_factory
):
    from app.models.chat_message import ChatMessage

    ctx = await _make_ctx(db_session, customer_factory, chat_session_factory)
    history = [
        ChatMessage(
            session_id=ctx.chat_session_id,
            sender_type=SenderType.CUSTOMER,
            content="I bought a laptop last week",
        )
    ]
    provider = MockLLMProvider(script=[LLMResponse(content="Got it!")])
    agent = SalesAgent(provider, ToolRegistry())

    await agent.respond(ctx, history=history, new_message="Is it in stock again?")
    sent_messages = provider.calls[0]["messages"]
    assert any(
        m.role == LLMRole.USER and m.content == "I bought a laptop last week"
        for m in sent_messages
    )


# --- AIGateway: end-to-end with persistence and rate limiting -----------


async def test_gateway_persists_customer_and_agent_messages(
    db_session, customer_factory, chat_session_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)

    provider = MockLLMProvider(script=[LLMResponse(content="Sure, happy to help!")])
    gateway = AIGateway(db_session, provider=provider)

    reply = await gateway.handle_customer_message(
        auth, chat_session.id, content="Hi there"
    )
    assert reply.text == "Sure, happy to help!"
    assert reply.products == []

    chat_service = ChatService(db_session)
    messages = await chat_service.list_messages(auth, chat_session.id)
    assert [m.sender_type for m in messages] == [
        SenderType.CUSTOMER,
        SenderType.AI_AGENT,
    ]
    assert messages[1].content == "Sure, happy to help!"


async def test_gateway_rejects_message_to_expired_session(
    db_session, customer_factory, chat_session_factory
):
    from datetime import datetime, timedelta, timezone

    from app.core.exceptions import SessionExpiredException

    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)
    chat_session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    gateway = AIGateway(db_session, provider=MockLLMProvider())
    with pytest.raises(SessionExpiredException):
        await gateway.handle_customer_message(auth, chat_session.id, content="hi")


async def test_gateway_enforces_session_message_cap(
    db_session, customer_factory, chat_session_factory
):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)
    chat_session.ai_message_count = 999999
    await db_session.commit()

    gateway = AIGateway(db_session, provider=MockLLMProvider())
    with pytest.raises(RateLimitException):
        await gateway.handle_customer_message(auth, chat_session.id, content="hi")


async def test_gateway_enforces_per_customer_minute_rate_limit(
    db_session, customer_factory, chat_session_factory
):
    from app.core.redis_client import reset_memory_fallback

    reset_memory_fallback()
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)

    from app.core.config import settings

    rate_limiter = AIRateLimiter()
    # make_customer_auth sets is_verified=True, so the verified per-minute
    # limit applies (default 10, but read from settings to not hard-code it).
    for _ in range(settings.ai_rate_limit_per_minute):
        provider = MockLLMProvider(script=[LLMResponse(content="ok")])
        gateway = AIGateway(db_session, provider=provider, rate_limiter=rate_limiter)
        await gateway.handle_customer_message(auth, chat_session.id, content="hi")

    provider = MockLLMProvider(script=[LLMResponse(content="ok")])
    gateway = AIGateway(db_session, provider=provider, rate_limiter=rate_limiter)
    with pytest.raises(RateLimitException):
        await gateway.handle_customer_message(auth, chat_session.id, content="hi again")
