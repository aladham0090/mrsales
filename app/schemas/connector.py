"""Connector API contracts (V1.0.0.7 round 2, Enhance.txt item 7; extended
for direct WhatsApp/Telegram webhooks).

Three shapes here: the store-facing toggle + credential settings, the
n8n-facing webhook contract (still used for Facebook/Instagram/X/TikTok/
YouTube — this backend does not talk to those platforms directly), and the
WhatsApp/Telegram credentials this backend DOES use directly to receive and
send messages on those two platforms without n8n.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ConnectorPlatform


class ConnectorSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    whatsapp_enabled: bool | None = None
    telegram_enabled: bool | None = None
    facebook_enabled: bool | None = None
    instagram_enabled: bool | None = None
    x_enabled: bool | None = None
    tiktok_enabled: bool | None = None
    youtube_enabled: bool | None = None

    # Write-only secrets (Meta Business + Telegram BotFather credentials).
    # Never echoed back in ConnectorSettingsResponse, same discipline as
    # Campaign.meta_api_key. Omit a field to leave it unchanged; an empty
    # string clears it.
    whatsapp_access_token: str | None = Field(default=None, max_length=512)
    whatsapp_phone_number_id: str | None = Field(default=None, max_length=64)
    whatsapp_verify_token: str | None = Field(default=None, max_length=200)
    telegram_bot_token: str | None = Field(default=None, max_length=200)


class ConnectorSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    whatsapp_enabled: bool
    telegram_enabled: bool
    facebook_enabled: bool
    instagram_enabled: bool
    x_enabled: bool
    tiktok_enabled: bool
    youtube_enabled: bool
    # Booleans only — never the secret values themselves (Section 30).
    whatsapp_configured: bool = Field(
        description="True once an access token, phone_number_id, and verify "
        "token are all set."
    )
    telegram_configured: bool = Field(
        description="True once a bot token is set."
    )


class ConnectorInboundRequest(BaseModel):
    """What n8n POSTs to `/connectors/inbound` for one incoming message.

    `platform` + `store_external_id` together identify which store's
    connector this is for. For WhatsApp, `store_external_id` is the store's
    `whatsapp_number` (Store.whatsapp_number) that the message arrived on;
    n8n is expected to have already resolved that number from its own
    WhatsApp Business API webhook payload. `conversation_id` is n8n's own
    identifier for the ongoing conversation (e.g. the customer's WhatsApp
    number) — this backend echoes it back unchanged so n8n can route the
    reply to the right chat without needing its own session table.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    platform: ConnectorPlatform
    store_external_id: str = Field(
        max_length=64,
        description="The store-side identifier the message arrived on, e.g. the WhatsApp number.",
    )
    conversation_id: str = Field(
        max_length=200,
        description="n8n's identifier for this conversation; echoed back unchanged.",
    )
    sender_name: str | None = Field(default=None, max_length=200)
    message_text: str = Field(min_length=1, max_length=4000)


class ConnectorInboundResponse(BaseModel):
    """What this backend hands back for n8n to relay to the platform."""

    conversation_id: str
    reply_text: str
    handled: bool = Field(
        description=(
            "False if the store/connector could not be resolved or the "
            "connector is turned off — n8n should not send `reply_text` to "
            "the customer in that case, only log it."
        )
    )
