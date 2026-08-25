"""Owner chat, the owner agent, and the report tools, against real Postgres.

The convergence guarantee from the architecture doc is a test here, not just a
design intent: a report tool and the equivalent REST-facing service method must
return the same figure for the same inputs, because they are the same call.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.ai.owner_agent import OwnerAgent
from app.ai.owner_registry import OwnerToolRegistry
from app.ai.providers.base import LLMResponse, ToolCallRequest
from app.ai.providers.mock import MockLLMProvider
from app.ai.tools.owner_base import OwnerToolContext
from app.core.enums import ChatSessionStatus, OrderStatus, SenderType
from app.core.exceptions import SessionExpiredException, SessionNotFoundException
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderLineInput,
)
from app.schemas.supplier import SupplierCreateRequest
from app.services.inventory_report_service import InventoryReportService
from app.services.inventory_service import InventoryService
from app.services.order_service import OrderService
from app.services.owner_chat_service import OwnerChatService
from app.services.purchase_order_service import PurchaseOrderService
from app.services.supplier_report_service import SupplierReportService
from app.services.supplier_service import SupplierService
from tests.conftest import make_customer_auth, make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _ctx(db_session, auth, session_id) -> OwnerToolContext:
    return OwnerToolContext(
        session=db_session, auth=auth, chat_session_id=session_id
    )


async def _owner_session(db_session, auth):
    return await OwnerChatService(db_session).start_session(auth)


# --- session lifecycle -------------------------------------------------------


async def test_start_session_is_scoped_to_the_token_store(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)

    session = await OwnerChatService(db_session).start_session(auth)

    assert session.store_id == store.id
    assert session.store_user_id == membership.id
    assert session.status is ChatSessionStatus.ACTIVE


async def test_another_stores_session_is_not_found(db_session, store_factory):
    user_a, store_a, membership_a = await store_factory()
    user_b, store_b, membership_b = await store_factory()
    service = OwnerChatService(db_session)
    session = await service.start_session(make_store_auth(user_a, store_a, membership_a))

    with pytest.raises(SessionNotFoundException):
        await service.get_own_session(
            make_store_auth(user_b, store_b, membership_b), session.id
        )


async def test_messages_round_trip_and_record_sender_type(
    db_session, store_factory
):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = OwnerChatService(db_session)
    session = await service.start_session(auth)

    await service.post_owner_message(auth, session.id, content="How are we doing?")
    await service.post_agent_message(session.id, content="Revenue is 100.00 EGP.")

    messages = await service.list_messages(auth, session.id)
    assert [m.sender_type for m in messages] == [
        SenderType.STORE,
        SenderType.AI_AGENT,
    ]
    assert messages[0].content == "How are we doing?"


async def test_ended_session_rejects_further_messages(db_session, store_factory):
    user, store, membership = await store_factory()
    auth = make_store_auth(user, store, membership)
    service = OwnerChatService(db_session)
    session = await service.start_session(auth)

    await service.end_own_session(auth, session.id)

    with pytest.raises(SessionExpiredException):
        await service.post_owner_message(auth, session.id, content="Still there?")


# --- report tools: convergence with the REST-facing services -----------------


async def test_sales_summary_tool_matches_the_report_service(
    db_session, store_factory, product_factory, customer_factory
):
    """The AI answer and the dashboard number are the same call."""
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    product = await product_factory(store.id, price=Decimal("50.00"))
    user, customer = await customer_factory()
    customer_auth = make_customer_auth(user, customer)
    order_service = OrderService(db_session)
    order = await order_service.create_order(
        customer_auth,
        OrderCreateRequest(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=2)],
            idempotency_key=uuid.uuid4().hex,
        ),
    )
    await order_service.update_status_as_store(
        store_auth, order.id, OrderStatus.CONFIRMED
    )
    session = await _owner_session(db_session, store_auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, store_auth, session.id), "get_sales_summary", {}
    )

    from app.services.report_service import ReportService

    dashboard = await ReportService(db_session).sales_dashboard(store_auth)
    assert result.ok is True
    assert result.data["revenue"] == str(dashboard.summary.revenue)
    assert result.data["order_count"] == dashboard.summary.order_count


async def test_units_sold_tool_matches_the_inventory_report_service(
    db_session, store_factory, product_factory, customer_factory
):
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    product = await product_factory(store.id, name="Blue Mug", price=Decimal("20.00"))
    user, customer = await customer_factory()
    order_service = OrderService(db_session)
    order = await order_service.create_order(
        make_customer_auth(user, customer),
        OrderCreateRequest(
            store_id=store.id,
            items=[CartLineInput(product_id=product.id, quantity=4)],
            idempotency_key=uuid.uuid4().hex,
        ),
    )
    await order_service.update_status_as_store(
        store_auth, order.id, OrderStatus.CONFIRMED
    )
    session = await _owner_session(db_session, store_auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, store_auth, session.id),
        "get_product_units_sold",
        {"product": "Blue Mug"},
    )

    direct = await InventoryReportService(db_session).units_sold_for_product(
        store_auth, product.id
    )
    assert result.ok is True
    assert result.data["units_sold"] == direct.units_sold == 4
    assert result.data["product_name"] == "Blue Mug"


async def test_inventory_status_tool_matches_the_dashboard(
    db_session, store_factory, product_factory
):
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    await product_factory(store.id, stock_quantity=Decimal("12"))
    session = await _owner_session(db_session, store_auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, store_auth, session.id), "get_inventory_status", {}
    )

    dashboard = await InventoryReportService(db_session).dashboard(store_auth)
    assert result.ok is True
    assert result.data["total_units"] == str(dashboard.summary.total_units)
    assert result.data["stock_value"] == str(dashboard.summary.stock_value)


async def test_supplier_spend_tool_matches_the_supplier_report_service(
    db_session, store_factory, product_factory
):
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    product = await product_factory(store.id)
    supplier = await SupplierService(db_session).create(
        store_auth, SupplierCreateRequest(name="Acme")
    )
    await PurchaseOrderService(db_session).create_draft(
        store_auth,
        PurchaseOrderCreateRequest(
            supplier_id=supplier.id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal("5"),
                    unit_cost=Decimal("20.00"),
                )
            ],
        ),
    )
    session = await _owner_session(db_session, store_auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, store_auth, session.id),
        "get_supplier_spend",
        {"supplier": "Acme"},
    )

    direct = await SupplierReportService(db_session).spend_summary(
        store_auth, supplier_id=supplier.id
    )
    assert result.ok is True
    assert result.data["total_cost"] == str(direct.total_cost) == "100.00"


async def test_stock_movement_tool_matches_the_ledger(
    db_session, store_factory, product_factory
):
    owner, store, membership = await store_factory()
    store_auth = make_store_auth(owner, store, membership)
    product = await product_factory(store.id, name="Widget", stock_quantity=Decimal("0"))
    await InventoryService(db_session).manual_adjustment(
        store_auth, product.id, Decimal("9")
    )
    session = await _owner_session(db_session, store_auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, store_auth, session.id),
        "get_stock_movement_history",
        {"product": "Widget"},
    )

    direct = await InventoryReportService(db_session).movement_history(
        store_auth, product.id
    )
    assert result.ok is True
    assert result.data["current_quantity"] == str(direct.current_quantity)
    assert len(result.data["movements"]) == 1


# --- tool safety -------------------------------------------------------------


async def test_a_tool_cannot_reach_another_stores_product_by_name(
    db_session, store_factory, product_factory
):
    """Name resolution is tenant-scoped: another store's product is invisible."""
    owner_a, store_a, membership_a = await store_factory()
    _, store_b, _ = await store_factory()
    auth_a = make_store_auth(owner_a, store_a, membership_a)
    await product_factory(store_b.id, name="Their Secret Widget")
    session = await _owner_session(db_session, auth_a)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, auth_a, session.id),
        "get_product_units_sold",
        {"product": "Their Secret Widget"},
    )

    assert result.ok is False
    assert "was found" in result.data["error"]


async def test_a_tool_cannot_be_given_a_store_id_argument(
    db_session, store_factory
):
    """Strict schemas: there is nowhere for the model to put a store id."""
    owner, store, membership = await store_factory()
    auth = make_store_auth(owner, store, membership)
    session = await _owner_session(db_session, auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, auth, session.id),
        "get_sales_summary",
        {"store_id": str(uuid.uuid4())},
    )

    assert result.ok is False
    assert result.data["error"] == "Invalid arguments for this tool."


async def test_unknown_tool_is_a_failure_not_a_crash(db_session, store_factory):
    owner, store, membership = await store_factory()
    auth = make_store_auth(owner, store, membership)
    session = await _owner_session(db_session, auth)

    result = await OwnerToolRegistry().dispatch(
        _ctx(db_session, auth, session.id), "delete_everything", {}
    )

    assert result.ok is False


async def test_owner_registry_exposes_no_customer_write_tools(db_session):
    """The owner agent is read-only: no cart, order, or discount tools."""
    names = OwnerToolRegistry().names()

    assert names == {
        "get_sales_summary",
        "get_product_units_sold",
        "get_inventory_status",
        "get_supplier_spend",
        "get_stock_movement_history",
    }
    assert not any(
        name in names
        for name in ("place_order", "quote_cart", "advance_discount_step")
    )


# --- agent loop --------------------------------------------------------------


async def test_agent_relays_a_tool_figure_without_recomputing_it(
    db_session, store_factory, product_factory
):
    """The scripted model asks for inventory, then answers from the result."""
    owner, store, membership = await store_factory()
    auth = make_store_auth(owner, store, membership)
    await product_factory(store.id, stock_quantity=Decimal("42"))
    session = await _owner_session(db_session, auth)

    provider = MockLLMProvider(
        script=[
            LLMResponse(
                content=None,
                tool_calls=(
                    ToolCallRequest(
                        id="call-1", name="get_inventory_status", arguments={}
                    ),
                ),
            ),
            LLMResponse(content="You have 42 units in stock."),
        ]
    )
    agent = OwnerAgent(provider, OwnerToolRegistry())

    reply = await agent.respond(
        _ctx(db_session, auth, session.id),
        history=[],
        new_message="How much stock do we have?",
    )

    assert reply == "You have 42 units in stock."
    # The tool result really was fed back to the model before it answered.
    tool_messages = [
        m for m in provider.calls[-1]["messages"] if m.role.value == "tool"
    ]
    assert tool_messages and "42.000" in tool_messages[0].content


async def test_agent_is_offered_only_owner_tools(db_session, store_factory):
    owner, store, membership = await store_factory()
    auth = make_store_auth(owner, store, membership)
    session = await _owner_session(db_session, auth)
    provider = MockLLMProvider(script=[LLMResponse(content="Hello.")])

    await OwnerAgent(provider, OwnerToolRegistry()).respond(
        _ctx(db_session, auth, session.id), history=[], new_message="Hi"
    )

    offered = {spec.name for spec in provider.calls[0]["tools"]}
    assert "get_sales_summary" in offered
    assert "place_order" not in offered
