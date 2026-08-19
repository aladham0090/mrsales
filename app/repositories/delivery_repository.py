"""Store delivery settings data access — Section 13."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.delivery import StoreDeliverySettings
from app.repositories.base import TenantRepository


class DeliveryRepository(TenantRepository[StoreDeliverySettings]):
    model = StoreDeliverySettings

    async def get_by_store(self, store_id: uuid.UUID) -> StoreDeliverySettings | None:
        """One settings row per store (enforced by a unique constraint)."""
        stmt = select(StoreDeliverySettings).where(
            StoreDeliverySettings.store_id == store_id
        )
        return await self._first(stmt)
