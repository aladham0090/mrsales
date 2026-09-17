"""Current-cost resolution shared by order creation and inventory valuation.

One function, reused everywhere a "what does this product currently cost us"
question comes up: `InventoryReportRepository.stock_value` (existing, stock
valuation) and order/POS-order creation (new, cost snapshotting for P&L).
Both use the same rule — cheapest current linked-supplier cost — so a
product's valuation and its sale-time COGS snapshot can never disagree about
what "current cost" means.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.supplier import ProductSupplier, Supplier


async def current_unit_costs(
    session: AsyncSession, store_id: uuid.UUID, product_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Decimal]:
    """Cheapest current supplier cost per product, scoped to the store.

    A product with no supplier link is simply absent from the returned dict
    — same "contributes nothing rather than a guessed figure" rule
    `InventoryReportRepository.stock_value` already follows.
    """
    if not product_ids:
        return {}
    stmt = (
        select(
            ProductSupplier.product_id,
            ProductSupplier.cost_price,
        )
        .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
        .where(
            Supplier.store_id == store_id,
            ProductSupplier.product_id.in_(product_ids),
        )
    )
    result = await session.execute(stmt)
    costs: dict[uuid.UUID, Decimal] = {}
    for product_id, cost_price in result.all():
        current = costs.get(product_id)
        if current is None or cost_price < current:
            costs[product_id] = cost_price
    return costs
