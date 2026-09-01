"""Campaign data access (V1.0.0.4).

`Campaign` is a `TenantRepository` (it has `store_id`). `CampaignProduct` has
no `store_id`; its tenancy is guaranteed by only ever being reached through a
campaign that was already tenant-checked, plus the service verifying every
product id belongs to the store before a link row is created.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.core.enums import CampaignStatus
from app.models.campaign import Campaign, CampaignProduct
from app.repositories.base import TenantRepository


class CampaignRepository(TenantRepository[Campaign]):
    model = Campaign

    async def get_for_store_loaded(
        self, campaign_id: uuid.UUID, store_id: uuid.UUID
    ) -> Campaign | None:
        """Fetch one campaign with its product links + product rows eagerly
        loaded, so a response serialiser never triggers an out-of-context
        lazy load.

        `populate_existing()` forces the eager load to overwrite any
        collection already cached on an identity-mapped `Campaign` — needed
        because `replace_products` mutates `campaign_products` with a bulk
        DELETE/INSERT the identity map does not observe.
        """
        stmt = (
            select(Campaign)
            .where(Campaign.id == campaign_id, Campaign.store_id == store_id)
            .execution_options(populate_existing=True)
            .options(
                selectinload(Campaign.products).selectinload(CampaignProduct.product)
            )
        )
        return await self._first(stmt)

    async def list_for_store_loaded(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        status: CampaignStatus | None = None,
    ) -> Sequence[Campaign]:
        stmt = select(Campaign).where(Campaign.store_id == store_id)
        if status is not None:
            stmt = stmt.where(Campaign.status == status)
        stmt = (
            stmt.options(
                selectinload(Campaign.products).selectinload(CampaignProduct.product)
            )
            .order_by(Campaign.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_store_filtered(
        self, store_id: uuid.UUID, *, status: CampaignStatus | None = None
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.store_id == store_id)
        )
        if status is not None:
            stmt = stmt.where(Campaign.status == status)
        return await self._count(stmt)

    async def replace_products(
        self, campaign_id: uuid.UUID, product_ids: Sequence[uuid.UUID]
    ) -> None:
        """Swap the advertised product set wholesale. Caller has already
        verified every id belongs to the campaign's store.

        Pure table operation — the identity map is reconciled afterwards by
        `get_for_store_loaded`'s `populate_existing=True` reload.
        """
        await self._session.execute(
            delete(CampaignProduct).where(
                CampaignProduct.campaign_id == campaign_id
            )
        )
        for product_id in dict.fromkeys(product_ids):  # de-dupe, keep order
            self._session.add(
                CampaignProduct(campaign_id=campaign_id, product_id=product_id)
            )
        await self._session.flush()
