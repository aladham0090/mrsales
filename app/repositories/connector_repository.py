"""Store connector settings data access (Enhance.txt item 7)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.connector import StoreConnectorSettings
from app.repositories.base import TenantRepository


class ConnectorRepository(TenantRepository[StoreConnectorSettings]):
    model = StoreConnectorSettings

    async def get_by_store(
        self, store_id: uuid.UUID
    ) -> StoreConnectorSettings | None:
        """One settings row per store (enforced by a unique constraint)."""
        stmt = select(StoreConnectorSettings).where(
            StoreConnectorSettings.store_id == store_id
        )
        return await self._first(stmt)

    async def get_by_whatsapp_number(
        self, whatsapp_number: str
    ) -> StoreConnectorSettings | None:
        """Resolves an inbound WhatsApp webhook to the store it belongs to.
        Joins through `Store.whatsapp_number`, the field the store already
        sets in its profile (Enhance.txt item 7's own text: "this means we
        will add this whats number of our AI")."""
        from app.models.store import Store

        stmt = (
            select(StoreConnectorSettings)
            .join(Store, Store.id == StoreConnectorSettings.store_id)
            .where(
                Store.whatsapp_number == whatsapp_number,
                StoreConnectorSettings.whatsapp_enabled.is_(True),
            )
        )
        return await self._first(stmt)

    async def get_by_whatsapp_phone_number_id(
        self, phone_number_id: str
    ) -> StoreConnectorSettings | None:
        """Resolves an inbound WhatsApp Cloud API webhook to the store it
        belongs to, keyed by Meta's own phone_number_id (present on every
        webhook payload) rather than the human phone number."""
        stmt = select(StoreConnectorSettings).where(
            StoreConnectorSettings.whatsapp_phone_number_id == phone_number_id,
            StoreConnectorSettings.whatsapp_enabled.is_(True),
        )
        return await self._first(stmt)

    async def get_by_whatsapp_verify_token(
        self, verify_token: str
    ) -> StoreConnectorSettings | None:
        """Resolves Meta's one-time webhook verification handshake to the
        store whose owner set this token via `PUT /connectors/settings`."""
        stmt = select(StoreConnectorSettings).where(
            StoreConnectorSettings.whatsapp_verify_token == verify_token
        )
        return await self._first(stmt)

    async def get_by_telegram_bot_token(
        self, bot_token: str
    ) -> StoreConnectorSettings | None:
        """Resolves an inbound Telegram webhook to the store it belongs to.
        The bot token is unique per store by construction (Telegram issues
        one token per bot), so it doubles as the routing key."""
        stmt = select(StoreConnectorSettings).where(
            StoreConnectorSettings.telegram_bot_token == bot_token,
            StoreConnectorSettings.telegram_enabled.is_(True),
        )
        return await self._first(stmt)
