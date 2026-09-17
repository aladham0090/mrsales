"""Store connector toggles (V1.0.0.7 round 2, Enhance.txt item 7).

One on/off switch per social/messaging platform, same one-row-per-store shape
as `StoreDeliverySettings`. Turning WhatsApp on is the store's signal that its
`whatsapp_number` should be handed to the owner's n8n workflow, which relays
inbound messages to `POST /connectors/inbound` and relays the reply back out
- see that route's docstring for the full contract. Nothing here talks to a
social platform directly; this module only records what the store wants on.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index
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

    store: Mapped[Store] = relationship("Store")

    __table_args__ = (Index("ix_store_connector_settings_store_id", "store_id"),)
