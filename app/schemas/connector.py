"""Connector API contracts (V1.0.0.7 round 2, Enhance.txt item 7).

Two shapes here: the store-facing toggle settings, and the n8n-facing webhook
contract. The webhook contract is deliberately platform-agnostic — n8n is
expected to translate WhatsApp/Facebook/etc.-specific payloads into this one
shape before calling in, and translate `ConnectorInboundResponse` back into
whatever the target platform's send-message API wants. This backend never
talks to Meta/WhatsApp/TikTok/etc. directly (out of scope this round, per the
owner's own call to build the n8n side separately).
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ConnectorPlatform


class ConnectorSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    whatsapp_enabled: bool | None = None
    facebook_enabled: bool | None = None
    instagram_enabled: bool | None = None
    x_enabled: bool | None = None
    tiktok_enabled: bool | None = None
    youtube_enabled: bool | None = None


class ConnectorSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    whatsapp_enabled: bool
    facebook_enabled: bool
    instagram_enabled: bool
    x_enabled: bool
    tiktok_enabled: bool
    youtube_enabled: bool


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
