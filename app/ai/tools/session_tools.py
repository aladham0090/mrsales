"""Session-scoped tools — Section 14 / 24.

`select_store` is how the agent records which store the customer is
shopping at for this session. It writes only `ChatSession.selected_store_id`
through `ChatService`, scoped to `ctx.auth`/`ctx.chat_session_id` — the LLM
supplies a store id, never a customer or session id.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.ai.tools.base import Tool, ToolArgs, ToolContext, ToolResult
from app.core.exceptions import AppException
from app.services.chat_service import ChatService
from app.services.delivery_service import DeliveryService


class SelectStoreArgs(ToolArgs):
    store_id: UUID


class SelectStoreTool(Tool):
    name = "select_store"
    description = (
        "Record which store the customer wants to shop with for the rest "
        "of this conversation. Call this once the customer has picked a "
        "store (e.g. from search_products or list_stores results)."
    )
    args_model = SelectStoreArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, SelectStoreArgs)
        try:
            await ChatService(ctx.session).select_store(
                ctx.auth, ctx.chat_session_id, args.store_id
            )
        except AppException as exc:
            return ToolResult.failure(exc.message)
        return ToolResult.success(selected=True)


class GetDeliveryQuoteArgs(ToolArgs):
    store_id: UUID
    order_net_amount: str  # Decimal-as-string; validated by DeliveryService


class GetDeliveryQuoteTool(Tool):
    name = "get_delivery_quote"
    description = (
        "Check whether a store offers delivery and what the fee would be "
        "for a given order subtotal (after discounts). Use this if the "
        "customer asks about delivery before quote_cart has already told "
        "you the delivery fee for their exact cart."
    )
    args_model = GetDeliveryQuoteArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetDeliveryQuoteArgs)
        try:
            amount = Decimal(args.order_net_amount)
        except InvalidOperation:
            return ToolResult.failure("order_net_amount must be a valid number.")

        try:
            quote = await DeliveryService(ctx.session).quote(
                args.store_id, order_net_amount=amount
            )
        except AppException as exc:
            return ToolResult.failure(exc.message)
        return ToolResult.success(
            available=quote.available,
            fee=str(quote.fee),
            free_above=str(quote.free_above) if quote.free_above is not None else None,
        )
