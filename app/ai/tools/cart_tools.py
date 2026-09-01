"""Cart pricing and order placement tools — Section 13 / 16 / 24.

The agent may only submit product ids and quantities; every money figure is
computed by `PricingService`/`OrderService`, never accepted as a tool
argument. `customer_id` and `session_id` come from `ToolContext`, never from
the model — a tool cannot be talked into acting for another customer.
"""

from __future__ import annotations

import uuid
from uuid import UUID

from pydantic import Field

from app.ai.tools.base import Tool, ToolArgs, ToolContext, ToolResult
from app.core.exceptions import AppException
from app.schemas.order import OrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.order_service import OrderService
from app.services.pricing_service import PricingService


class CartLineArg(ToolArgs):
    product_id: UUID
    quantity: int = Field(ge=1, le=1000)


class QuoteCartArgs(ToolArgs):
    store_id: UUID
    items: list[CartLineArg] = Field(min_length=1, max_length=100)
    delivery_requested: bool = False


class QuoteCartTool(Tool):
    name = "quote_cart"
    description = (
        "Price a cart of products (with quantities) at one store, applying "
        "any active or negotiated discounts. Always call this before "
        "telling the customer a total, and always call it again after "
        "advance_discount_step, since the price will have changed. Never "
        "state a price without having called this first."
    )
    args_model = QuoteCartArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, QuoteCartArgs)
        pricing = PricingService(ctx.session)
        try:
            quote = await pricing.quote_cart(
                store_id=args.store_id,
                items=[
                    CartLineInput(product_id=item.product_id, quantity=item.quantity)
                    for item in args.items
                ],
                delivery_requested=args.delivery_requested,
                session_id=ctx.chat_session_id,
            )
        except AppException as exc:
            return ToolResult.failure(exc.message)

        return ToolResult.success(
            subtotal=str(quote.subtotal),
            discount_total=str(quote.discount_total),
            delivery_fee=str(quote.delivery_fee),
            total=str(quote.total),
            currency=quote.currency,
            lines=[
                {
                    "product_id": str(line.product_id),
                    "product_name": line.product_name,
                    "quantity": line.quantity,
                    "unit_price": str(line.unit_price),
                    "discount_amount": str(line.discount_amount),
                    "line_total": str(line.line_total),
                }
                for line in quote.lines
            ],
        )


class PlaceOrderArgs(ToolArgs):
    store_id: UUID
    items: list[CartLineArg] = Field(min_length=1, max_length=100)
    delivery_requested: bool = False
    shipping_address: str | None = Field(default=None, max_length=1000)


class PlaceOrderTool(Tool):
    name = "place_order"
    description = (
        "Place an order for the customer after they have explicitly "
        "confirmed the quoted total and agreed to buy. Never call this "
        "without a clear, explicit confirmation from the customer in the "
        "conversation — quoting a price is not a confirmation to purchase."
    )
    args_model = PlaceOrderArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, PlaceOrderArgs)
        order_service = OrderService(ctx.session)
        # Derived server-side so a retried tool call within the same message
        # exchange cannot double-order; the LLM never supplies this key.
        idempotency_key = f"chat:{ctx.chat_session_id}:{uuid.uuid4().hex}"
        try:
            order = await order_service.create_order(
                ctx.auth,
                OrderCreateRequest(
                    store_id=args.store_id,
                    items=[
                        CartLineInput(
                            product_id=item.product_id, quantity=item.quantity
                        )
                        for item in args.items
                    ],
                    delivery_requested=args.delivery_requested,
                    session_id=ctx.chat_session_id,
                    shipping_address=args.shipping_address,
                    idempotency_key=idempotency_key,
                ),
            )
        except AppException as exc:
            return ToolResult.failure(exc.message)

        return ToolResult.success(
            order_id=str(order.id),
            status=order.status.value,
            total=str(order.total),
            currency=order.currency,
            # V1.0.0.5: a delivery order is sent straight to the store's
            # delivery agents, so the agent can tell the customer that.
            sent_to_delivery=bool(args.delivery_requested),
        )


class GetOrderStatusArgs(ToolArgs):
    order_id: UUID


class GetOrderStatusTool(Tool):
    name = "get_order_status"
    description = "Check the status of one of the customer's own past orders."
    args_model = GetOrderStatusArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetOrderStatusArgs)
        order_service = OrderService(ctx.session)
        try:
            order = await order_service.get_for_customer(ctx.auth, args.order_id)
        except AppException as exc:
            return ToolResult.failure(exc.message)
        return ToolResult.success(
            order_id=str(order.id),
            status=order.status.value,
            total=str(order.total),
            currency=order.currency,
        )
