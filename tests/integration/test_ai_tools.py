"""AI gateway: tool registry and individual tools, against the real database.

Covers ARCHITECTURE.md section 24's guarantees: strict argument validation
(untrusted LLM input), server-side identity injection (a tool cannot act for
another customer or invent a store/session id), and the "no numeric input"
constraint on the discount ladder tool.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.ai.registry import ToolRegistry
from app.ai.tools.base import ToolContext
from app.core.enums import DiscountType
from app.models.discount import Discount
from tests.conftest import make_customer_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _add_discount(
    db_session,
    store_id,
    *,
    product_id=None,
    value=Decimal("10.00"),
    steps=None,
    max_step=None,
) -> Discount:
    now = datetime.now(timezone.utc)
    discount = Discount(
        store_id=store_id,
        product_id=product_id,
        name="AI tool test discount",
        discount_type=DiscountType.PERCENTAGE,
        discount_value=value,
        start_at=now - timedelta(minutes=5),
        end_at=now + timedelta(days=1),
        is_active=True,
        steps=steps,
        max_step=max_step,
    )
    db_session.add(discount)
    await db_session.commit()
    return discount


async def _make_session_ctx(db_session, customer_factory, chat_session_factory):
    user, customer = await customer_factory()
    auth = make_customer_auth(user, customer)
    chat_session = await chat_session_factory(customer.id)
    return ToolContext(session=db_session, auth=auth, chat_session_id=chat_session.id)


# --- registry dispatch: validation boundary ---------------------------------


async def test_dispatch_unknown_tool_fails_gracefully(
    db_session, customer_factory, chat_session_factory
):
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(ctx, "definitely_not_a_real_tool", {})
    assert result.ok is False


async def test_dispatch_rejects_malformed_arguments_without_crashing(
    db_session, customer_factory, chat_session_factory
):
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    # product_id is required and must be a UUID; garbage must not raise.
    result = await registry.dispatch(ctx, "get_product_details", {"product_id": "not-a-uuid"})
    assert result.ok is False


async def test_dispatch_rejects_unexpected_extra_field(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    """extra='forbid' on ToolArgs: an LLM trying to smuggle in e.g. a
    discount_value must be rejected outright, not silently dropped."""
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(
        ctx,
        "advance_discount_step",
        {
            "product_id": str(product.id),
            "reason": "negotiating",
            "discount_value": "999.00",  # not part of the schema
        },
    )
    assert result.ok is False


# --- search / product tools --------------------------------------------


async def test_search_products_tool_finds_active_products(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store, _ = await store_factory()
    await product_factory(store.id, name="Wireless Mouse", price=Decimal("15.00"))
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(ctx, "search_products", {"query": "Mouse"})
    assert result.ok is True
    assert any(p["name"] == "Wireless Mouse" for p in result.data["products"])


# --- advance_discount_step: no numeric input, one escalation only -----------


async def test_advance_discount_step_tool_has_no_numeric_argument_in_schema():
    from app.ai.tools.discount_tools import AdvanceDiscountStepTool

    schema = AdvanceDiscountStepTool.args_model.model_json_schema()
    properties = set(schema.get("properties", {}).keys())
    assert properties == {"product_id", "reason"}


async def test_advance_discount_step_tool_requires_a_selected_store(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    await _add_discount(db_session, store.id, product_id=product.id, steps=["5", "10"], max_step=1)
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    # No select_store call happened yet.
    result = await registry.dispatch(
        ctx,
        "advance_discount_step",
        {"product_id": str(product.id), "reason": "asking for a deal"},
    )
    assert result.ok is False


async def test_advance_discount_step_tool_end_to_end(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id)
    await _add_discount(
        db_session, store.id, product_id=product.id, steps=["5", "10"], max_step=1
    )
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    await registry.dispatch(ctx, "select_store", {"store_id": str(store.id)})

    first = await registry.dispatch(
        ctx,
        "advance_discount_step",
        {"product_id": str(product.id), "reason": "asking politely"},
    )
    assert first.ok is True
    assert first.data["advanced"] is True
    assert first.data["current_value"] == "5"

    # One escalation per (session, product): second attempt does not advance.
    second = await registry.dispatch(
        ctx,
        "advance_discount_step",
        {"product_id": str(product.id), "reason": "asking again"},
    )
    assert second.ok is True
    assert second.data["advanced"] is False


# --- cart pricing / order tools: identity injection --------------------


async def test_quote_cart_tool_computes_server_side_total(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("25.00"))
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(
        ctx,
        "quote_cart",
        {
            "store_id": str(store.id),
            "items": [{"product_id": str(product.id), "quantity": 2}],
        },
    )
    assert result.ok is True
    assert result.data["total"] == "50.00"


async def test_place_order_tool_uses_the_context_customer_never_a_supplied_one(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    """The schema has no customer_id field at all — verified structurally —
    and the order that gets created belongs to ctx.auth's customer."""
    from app.ai.tools.cart_tools import PlaceOrderArgs

    schema = PlaceOrderArgs.model_json_schema()
    assert "customer_id" not in schema.get("properties", {})

    _, store, _ = await store_factory()
    product = await product_factory(store.id, price=Decimal("30.00"))
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(
        ctx,
        "place_order",
        {"store_id": str(store.id), "items": [{"product_id": str(product.id), "quantity": 1}]},
    )
    assert result.ok is True

    from app.services.order_service import OrderService

    order = await OrderService(db_session).get_for_customer(
        ctx.auth, uuid.UUID(result.data["order_id"])
    )
    assert order.customer_id == ctx.auth.require_customer_id()


async def test_place_order_tool_rejects_products_from_another_store(
    db_session, customer_factory, chat_session_factory, store_factory, product_factory
):
    _, store_a, _ = await store_factory()
    _, store_b, _ = await store_factory()
    foreign_product = await product_factory(store_b.id)
    ctx = await _make_session_ctx(db_session, customer_factory, chat_session_factory)
    registry = ToolRegistry()

    result = await registry.dispatch(
        ctx,
        "place_order",
        {
            "store_id": str(store_a.id),
            "items": [{"product_id": str(foreign_product.id), "quantity": 1}],
        },
    )
    assert result.ok is False
