"""Discount tools — Section 12 / 24.

`advance_discount_step` is the tool the whole "AI cannot set a price"
guarantee depends on: its argument schema has no numeric field at all — the
agent can request "advance" and nothing else. The actual step value always
comes from `DiscountService`, which reads it from the database.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from app.ai.tools.base import Tool, ToolArgs, ToolContext, ToolResult
from app.core.exceptions import AppException
from app.services.discount_service import DiscountService


class ListActiveDiscountsArgs(ToolArgs):
    store_id: UUID
    product_id: UUID | None = None


class ListActiveDiscountsTool(Tool):
    name = "list_active_discounts"
    description = (
        "List currently active discounts for a store, optionally for one "
        "product. Use this before quoting a price if the customer asks "
        "about deals or discounts."
    )
    args_model = ListActiveDiscountsArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, ListActiveDiscountsArgs)
        discounts = await DiscountService(ctx.session).list_active_for_customer(
            args.store_id, product_id=args.product_id
        )
        return ToolResult.success(
            discounts=[
                {
                    "id": str(d.id),
                    "name": d.name,
                    "discount_type": d.discount_type.value,
                    "discount_value": str(d.discount_value),
                    "product_id": str(d.product_id) if d.product_id else None,
                }
                for d in discounts
            ]
        )


class AdvanceDiscountStepArgs(ToolArgs):
    """No numeric field, by design (Section 12). `reason` is a free-text
    justification for the audit log, never a value the ladder moves to."""

    product_id: UUID
    reason: str = Field(min_length=1, max_length=500)


class AdvanceDiscountStepTool(Tool):
    name = "advance_discount_step"
    description = (
        "Move one step up this product's negotiation discount ladder for "
        "the current session, if the store has configured one. Call this "
        "only when the customer is negotiating and has not already "
        "received an escalation for this product in this session — it can "
        "only be used once per product per session and never skips a step. "
        "You cannot choose or request a specific discount amount."
    )
    args_model = AdvanceDiscountStepArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, AdvanceDiscountStepArgs)
        store_id = await ctx.selected_store_id()
        if store_id is None:
            return ToolResult.failure(
                "No store is selected for this session yet; ask the "
                "customer which store they are shopping with first."
            )
        service = DiscountService(ctx.session)
        try:
            result = await service.advance_discount_step(
                session_id=ctx.chat_session_id,
                store_id=store_id,
                product_id=args.product_id,
                actor_user_id=None,
                reason=args.reason,
            )
        except AppException as exc:
            return ToolResult.failure(exc.message)

        return ToolResult.success(
            advanced=result.advanced,
            at_ceiling=result.at_ceiling,
            current_value=str(result.current_value),
            discount_type=result.discount_type.value,
        )
