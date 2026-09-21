"""Combo discovery tool — Items/Batches/Combos round, Section 24.

Read-only, store-scoped: a combo's `store_id` reaches the agent only through
an already-active-store result (search_products/list_stores/select_store),
so this tool trusts it the same way `list_active_discounts` trusts its
`store_id` argument.
"""

from __future__ import annotations

from uuid import UUID

from app.ai.tools.base import Tool, ToolArgs, ToolContext, ToolResult
from app.services.combo_service import ComboService


class ListCombosArgs(ToolArgs):
    store_id: UUID


class ListCombosTool(Tool):
    name = "list_combos"
    description = (
        "List a store's currently active combo deals (bundles of products "
        "sold together at one combo price), with each combo's real "
        "component products and how many are available to sell right now. "
        "Call this when the customer might benefit from a bundle — e.g. "
        "they are looking at a product that is part of a combo, or ask "
        "about deals/bundles — so you can offer a real one instead of "
        "guessing."
    )
    args_model = ListCombosArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, ListCombosArgs)
        combos = await ComboService(ctx.session).list_active_for_customer(
            args.store_id
        )
        if not combos:
            return ToolResult.success(combos=[], message="No active combos for this store.")
        return ToolResult.success(
            combos=[
                {
                    "id": str(combo.id),
                    "name": combo.name,
                    "price": str(combo.price),
                    "currency": combo.currency,
                    "available_quantity": str(combo.available_quantity),
                    "components": [
                        {
                            "product_id": str(c.product_id),
                            "product_name": c.product_name,
                            "quantity": str(c.quantity),
                        }
                        for c in combo.components
                    ],
                }
                for combo in combos
            ]
        )
