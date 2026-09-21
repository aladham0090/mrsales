"""Store connector toggles (V1.0.0.7 round 2, Enhance.txt item 7; extended for
direct WhatsApp/Telegram webhooks).

One on/off switch per social/messaging platform, same one-row-per-store shape
as `StoreDeliverySettings`. WhatsApp and Telegram are wired end-to-end into
this backend directly (`app/api/v1/whatsapp_webhook_routes.py` /
`telegram_webhook_routes.py`) — no n8n involved for either. The remaining
platforms (Facebook/Instagram/X/TikTok/YouTube) still go through the
n8n-facing `POST /connectors/inbound` contract; see that route's docstring.

Every `*_access_token` / `*_bot_token` / `*_verify_token` field here is a
secret: never returned in `ConnectorSettingsResponse`, never logged, same
discipline as `Campaign.meta_api_key`. Turning a platform on with no
credentials set simply means inbound webhooks for it resolve to "not
configured" rather than crashing.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.store import Store


class StoreConnectorSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "store_connector_settings"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    whatsapp_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    telegram_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    facebook_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    instagram_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    x_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tiktok_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    youtube_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    # --- WhatsApp Cloud API credentials (Meta Business per store) ---------
    # Meta's permanent access token for this store's WhatsApp Business
    # number — required to send a reply back out. The number itself stays
    # on `Store.whatsapp_number` (unchanged from the n8n round).
    whatsapp_access_token: Mapped[str | None] = mapped_column(
        String(512), nullable=True
    )
    # Meta's own internal id for the store's registered number (distinct
    # from the human phone number) — required on every send-message call.
    whatsapp_phone_number_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # A string the store picks itself, presented once during Meta's webhook
    # verification handshake (the `hub.verify_token` challenge).
    whatsapp_verify_token: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )

    # --- Telegram Bot API credentials --------------------------------------
    # From @BotFather. Doubles as this store's unique webhook routing key
    # (see `uq_store_connector_settings_telegram_bot_token`) since a bot
    # token is unique per bot by construction.
    telegram_bot_token: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )

    store: Mapped[Store] = relationship("Store")

    __table_args__ = (
        UniqueConstraint(
            "telegram_bot_token", name="uq_store_connector_settings_telegram_bot_token"
        ),
        Index("ix_store_connector_settings_store_id", "store_id"),
    )
