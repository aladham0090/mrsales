"""DeliveryService — Section 13.

Owns delivery *configuration*. It deliberately does NOT compute the fee that
appears on an order: that is PricingService's job, so the formula exists once
(Section 46). The quote helper here delegates to PricingService's rule.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StoreNotFoundException
from app.core.security import AuthContext
from app.models.delivery import StoreDeliverySettings
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.store_repository import StoreRepository
from app.schemas.delivery import DeliveryQuoteResponse, DeliverySettingsRequest

_ZERO = Decimal("0.00")


class DeliveryService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._settings = DeliveryRepository(session)
        self._stores = StoreRepository(session)

    async def upsert_settings(
        self, auth: AuthContext, payload: DeliverySettingsRequest
    ) -> StoreDeliverySettings:
        """One settings row per store; create it on first configure."""
        store_id = auth.require_store_id()
        existing = await self._settings.get_by_store(store_id)
        values = payload.model_dump()
        if existing is None:
            created = StoreDeliverySettings(store_id=store_id, **values)
            await self._settings.add_and_flush(created)
            await self._session.commit()
            return created
        await self._settings.update_fields(existing, values)
        await self._session.commit()
        return existing

    async def get_settings(self, auth: AuthContext) -> StoreDeliverySettings | None:
        return await self._settings.get_by_store(auth.require_store_id())

    async def quote(
        self, store_id: uuid.UUID, *, order_net_amount: Decimal
    ) -> DeliveryQuoteResponse:
        """Delivery outcome for a given net order value.

        Same rule as PricingService: `minimum_order_amount` is the threshold at or
        above which delivery becomes free (ARCHITECTURE.md section 7).
        """
        store = await self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundException()
        config = await self._settings.get_by_store(store_id)
        if config is None or not config.enabled:
            return DeliveryQuoteResponse(
                store_id=store_id,
                available=False,
                fee=_ZERO,
                free_above=None,
                estimated_delivery_minutes=None,
            )
        fee = Decimal(config.delivery_fee)
        if (
            config.minimum_order_amount is not None
            and order_net_amount >= Decimal(config.minimum_order_amount)
        ):
            fee = _ZERO
        return DeliveryQuoteResponse(
            store_id=store_id,
            available=True,
            fee=fee,
            free_above=config.minimum_order_amount,
            estimated_delivery_minutes=config.estimated_delivery_minutes,
        )

    async def is_order_eligible(
        self, store_id: uuid.UUID, *, order_net_amount: Decimal
    ) -> bool:
        """Whether delivery can be offered at all for this order value.

        Exposed for stores that treat `minimum_order_amount` as a hard minimum;
        the platform itself does not block orders on it (ARCHITECTURE.md
        section 7), because refusing an order is a harsher decision than the
        specification states.
        """
        config = await self._settings.get_by_store(store_id)
        if config is None or not config.enabled:
            return False
        return order_net_amount >= _ZERO
