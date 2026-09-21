"""ToolRegistry — Section 24.

The single place that knows every tool the agent may call. Dispatch validates
the LLM's raw arguments against the tool's strict Pydantic schema before the
handler runs; a validation failure becomes a `ToolResult` failure fed back to
the model, never an unhandled exception.
"""

from __future__ import annotations

from pydantic import ValidationError

from app.ai.providers.base import ToolSpec
from app.ai.tools.base import Tool, ToolContext, ToolResult
from app.ai.tools.cart_tools import GetOrderStatusTool, PlaceOrderTool, QuoteCartTool
from app.ai.tools.combo_tools import ListCombosTool
from app.ai.tools.discount_tools import AdvanceDiscountStepTool, ListActiveDiscountsTool
from app.ai.tools.product_tools import (
    FindNearbyStoresTool,
    GetProductDetailsTool,
    ListCategoriesTool,
    ListStoresTool,
    SearchProductsTool,
)
from app.ai.tools.session_tools import GetDeliveryQuoteTool, SelectStoreTool

_DEFAULT_TOOLS: tuple[type[Tool], ...] = (
    SearchProductsTool,
    GetProductDetailsTool,
    ListCategoriesTool,
    ListStoresTool,
    FindNearbyStoresTool,
    ListActiveDiscountsTool,
    ListCombosTool,
    AdvanceDiscountStepTool,
    SelectStoreTool,
    GetDeliveryQuoteTool,
    QuoteCartTool,
    PlaceOrderTool,
    GetOrderStatusTool,
)


class ToolRegistry:
    def __init__(self, tools: tuple[type[Tool], ...] = _DEFAULT_TOOLS) -> None:
        self._tools: dict[str, Tool] = {cls.name: cls() for cls in tools}

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]

    def names(self) -> frozenset[str]:
        return frozenset(self._tools.keys())

    async def dispatch(
        self, ctx: ToolContext, name: str, raw_arguments: dict
    ) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult.failure(f"Unknown tool: {name}")
        try:
            args = tool.parse_arguments(raw_arguments)
        except ValidationError as exc:
            return ToolResult.failure(
                "Invalid arguments for this tool.", details=exc.errors(include_url=False)
            )
        return await tool.run(ctx, args)
