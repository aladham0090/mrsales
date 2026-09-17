"""OwnerToolRegistry — the single place that knows every owner-callable tool.

Separate from `ToolRegistry` rather than a flag on it: the two dispatch
different context types, so an owner tool can never be reached from a customer
conversation (or vice versa) even by mistake.
"""

from __future__ import annotations

from pydantic import ValidationError

from app.ai.providers.base import ToolSpec
from app.ai.tools.base import ToolResult
from app.ai.tools.owner_base import OwnerToolContext
from app.ai.tools.report_tools import (
    GetBusinessInsightsTool,
    GetCustomersReportTool,
    GetExecutiveOverviewTool,
    GetExpensesReportTool,
    GetInventoryForecastTool,
    GetInventoryStatusTool,
    GetPaymentsReportTool,
    GetProductPerformanceTool,
    GetProductUnitsSoldTool,
    GetProfitAndLossTool,
    GetSalesSummaryTool,
    GetSlowMoversTool,
    GetStaffReportTool,
    GetStockLedgerTool,
    GetStockListTool,
    GetStockMovementHistoryTool,
    GetSupplierReliabilityTool,
    GetSupplierSpendTool,
    OwnerTool,
)

_DEFAULT_OWNER_TOOLS: tuple[type[OwnerTool], ...] = (
    GetSalesSummaryTool,
    GetProductUnitsSoldTool,
    GetInventoryStatusTool,
    GetStockListTool,
    GetSupplierSpendTool,
    GetStockMovementHistoryTool,
    # SQL reporting round: one tool per blueprint report.
    GetExecutiveOverviewTool,
    GetProductPerformanceTool,
    GetSlowMoversTool,
    GetInventoryForecastTool,
    GetCustomersReportTool,
    GetExpensesReportTool,
    GetProfitAndLossTool,
    GetPaymentsReportTool,
    GetStaffReportTool,
    GetSupplierReliabilityTool,
    GetStockLedgerTool,
    GetBusinessInsightsTool,
)


class OwnerToolRegistry:
    def __init__(
        self, tools: tuple[type[OwnerTool], ...] = _DEFAULT_OWNER_TOOLS
    ) -> None:
        self._tools: dict[str, OwnerTool] = {cls.name: cls() for cls in tools}

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]

    def names(self) -> frozenset[str]:
        return frozenset(self._tools.keys())

    async def dispatch(
        self, ctx: OwnerToolContext, name: str, raw_arguments: dict
    ) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult.failure(f"Unknown tool: {name}")
        try:
            args = tool.parse_arguments(raw_arguments)
        except ValidationError as exc:
            return ToolResult.failure(
                "Invalid arguments for this tool.",
                details=exc.errors(include_url=False),
            )
        return await tool.run(ctx, args)
