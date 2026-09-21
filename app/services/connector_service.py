"""ConnectorService — store connector toggles + the n8n-facing webhook
(V1.0.0.7 round 2, Enhance.txt item 7).

Scope note (confirmed with the owner before this round): this round ships the
toggle settings and the webhook *contract* n8n integrates against — resolving
an inbound message to the right store and handing back a reply payload. It
deliberately does NOT run the inbound text through the full sales-agent chat
pipeline yet: that pipeline is built around an authenticated `Customer`
identity (`AuthContext.require_customer_id()`), and a WhatsApp/social sender
has no platform account at all. Wiring an anonymous-sender identity into the
chat/agent stack is real design work of its own and was explicitly deferred
to a follow-up round when the actual n8n workflow is built. For now a
resolved, connector-enabled message gets an acknowledgement reply; an
unresolved one is reported as `handled=False` so n8n never relays a reply to
a customer for a store that isn't listening.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction, ConnectorPlatform
from app.core.security import AuthContext
from app.models.connector import StoreConnectorSettings
from app.repositories.audit_repository import AuditRepository
from app.repositories.connector_repository import ConnectorRepository
from app.schemas.connector import (
    ConnectorInboundRequest,
    ConnectorInboundResponse,
    ConnectorSettingsResponse,
)

_PLATFORM_ENABLED_FIELD = {
    ConnectorPlatform.WHATSAPP: "whatsapp_enabled",
    ConnectorPlatform.TELEGRAM: "telegram_enabled",
    ConnectorPlatform.FACEBOOK: "facebook_enabled",
    ConnectorPlatform.INSTAGRAM: "instagram_enabled",
    ConnectorPlatform.X: "x_enabled",
    ConnectorPlatform.TIKTOK: "tiktok_enabled",
    ConnectorPlatform.YOUTUBE: "youtube_enabled",
}


def to_settings_response(row: StoreConnectorSettings) -> ConnectorSettingsResponse:
    """Builds the public response, deriving the two `*_configured` booleans
    instead of ever serializing a secret value (Section 30)."""
    return ConnectorSettingsResponse(
        id=row.id,
        store_id=row.store_id,
        whatsapp_enabled=row.whatsapp_enabled,
        telegram_enabled=row.telegram_enabled,
        facebook_enabled=row.facebook_enabled,
        instagram_enabled=row.instagram_enabled,
        x_enabled=row.x_enabled,
        tiktok_enabled=row.tiktok_enabled,
        youtube_enabled=row.youtube_enabled,
        whatsapp_configured=bool(
            row.whatsapp_access_token
            and row.whatsapp_phone_number_id
            and row.whatsapp_verify_token
        ),
        telegram_configured=bool(row.telegram_bot_token),
    )


class ConnectorService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._connectors = ConnectorRepository(session)
        self._audit = AuditRepository(session)

    # --- store-facing settings ------------------------------------------

    async def get_settings(self, auth: AuthContext) -> StoreConnectorSettings:
        store_id = auth.require_store_id()
        existing = await self._connectors.get_by_store(store_id)
        if existing is not None:
            return existing
        # No row yet means every toggle defaults to off; materialise it on
        # first read so the response always has a real id to update against.
        created = StoreConnectorSettings(store_id=store_id)
        await self._connectors.add_and_flush(created)
        await self._session.commit()
        return created

    async def update_settings(
        self, auth: AuthContext, values: dict, *, ip_address: str | None = None
    ) -> StoreConnectorSettings:
        settings_row = await self.get_settings(auth)
        if values:
            await self._connectors.update_fields(settings_row, values)
            await self._audit.record(
                action=AuditAction.CONNECTOR_SETTINGS_UPDATED,
                actor_user_id=auth.user_id,
                store_id=auth.require_store_id(),
                entity_type="store_connector_settings",
                entity_id=settings_row.id,
                metadata={"fields": sorted(values.keys())},
                ip_address=ip_address,
            )
            await self._session.commit()
        return settings_row

    # --- n8n-facing webhook ----------------------------------------------

    async def handle_inbound(
        self, payload: ConnectorInboundRequest
    ) -> ConnectorInboundResponse:
        """Resolve which store this message is for and whether its connector
        is switched on. See the module docstring for what this does and does
        not do yet."""
        settings_row = None
        if payload.platform is ConnectorPlatform.WHATSAPP:
            settings_row = await self._connectors.get_by_whatsapp_number(
                payload.store_external_id
            )
        # Other platforms don't yet have a store-identifying field to key
        # off (Facebook/Instagram/etc. need a page/handle id on the store
        # profile, which is a later round's addition) — WhatsApp is the only
        # platform Enhance.txt actually describes wiring end-to-end.

        if settings_row is None:
            return ConnectorInboundResponse(
                conversation_id=payload.conversation_id,
                reply_text="",
                handled=False,
            )

        enabled_field = _PLATFORM_ENABLED_FIELD[payload.platform]
        if not getattr(settings_row, enabled_field):
            return ConnectorInboundResponse(
                conversation_id=payload.conversation_id,
                reply_text="",
                handled=False,
            )

        await self._audit.record(
            action=AuditAction.WHATSAPP_HANDOFF,
            actor_user_id=None,
            store_id=settings_row.store_id,
            entity_type="store_connector_settings",
            entity_id=settings_row.id,
            metadata={
                "platform": payload.platform.value,
                "conversation_id": payload.conversation_id,
            },
        )
        await self._session.commit()

        return ConnectorInboundResponse(
            conversation_id=payload.conversation_id,
            reply_text=(
                "Thanks for reaching out! A member of our team (or our "
                "assistant) will get back to you here shortly."
            ),
            handled=True,
        )
