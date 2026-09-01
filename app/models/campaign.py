"""Advertising campaigns (V1.0.0.4).

A store fills in a brief — which of its own products to advertise, a daily
budget, a target audience, a run length, and its social/messaging handles —
and the campaign workflow turns that brief into AI-generated ad creative
(headline, primary text, description, call-to-action, targeting summary)
using the same LLM provider the chat agents use.

Two hard rules encoded here:
  * every advertised product must belong to the same store as the campaign
    (enforced in ``CampaignService``; the join table has no cross-store
    guard of its own);
  * ``meta_api_key`` is a secret — it is never returned in an API response
    and never logged. It lives in its own column so responses can select
    every other column freely.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import CampaignStatus
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.store import Store


class Campaign(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "campaigns"

    store_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[CampaignStatus] = mapped_column(
        Enum(CampaignStatus, name="campaign_status"),
        nullable=False,
        default=CampaignStatus.DRAFT,
    )

    # --- the store's brief -------------------------------------------------
    daily_budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    target_audience: Mapped[str] = mapped_column(Text, nullable=False)
    duration_days: Mapped[int] = mapped_column(nullable=False)

    # Social / messaging handles the store supplied. Free-form (name or URL).
    facebook_page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    instagram_page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tiktok_page: Mapped[str | None] = mapped_column(String(500), nullable=True)
    whatsapp_business_number: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )

    # Secret. Never serialised into a response; never logged. Nullable so a
    # store can save a brief before it has Meta credentials.
    meta_api_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # --- scheduling (set when the store launches it) ----------------------
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- generated ad creative (the workflow output) ---------------------
    # A JSON object: {headline, primary_text, description, call_to_action,
    # targeting_summary, hashtags: [...]}. NULL until generation has run.
    ad_creative: Mapped[dict | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    creative_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    creative_generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    store: Mapped[Store] = relationship("Store")
    products: Mapped[list[CampaignProduct]] = relationship(
        "CampaignProduct",
        back_populates="campaign",
        cascade="all, delete-orphan",
        order_by="CampaignProduct.created_at",
    )

    __table_args__ = (
        CheckConstraint("daily_budget > 0", name="ck_campaigns_daily_budget_positive"),
        CheckConstraint("duration_days > 0", name="ck_campaigns_duration_positive"),
        CheckConstraint(
            "duration_days <= 3650", name="ck_campaigns_duration_within_10y"
        ),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_campaigns_window_valid",
        ),
        CheckConstraint("length(name) > 0", name="ck_campaigns_name_present"),
        CheckConstraint(
            "length(target_audience) > 0", name="ck_campaigns_audience_present"
        ),
        Index("ix_campaigns_store_id", "store_id"),
        Index("ix_campaigns_status", "status"),
        Index("ix_campaigns_store_status", "store_id", "status"),
        Index("ix_campaigns_created_at", "created_at"),
    )

    @property
    def has_meta_key(self) -> bool:
        """True when Meta credentials are on file — safe to expose (the key
        itself is not)."""
        return bool(self.meta_api_key)


class CampaignProduct(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One product a campaign advertises. Store ownership of the product is
    verified by ``CampaignService`` before the row is created — RESTRICT on
    the product FK so an advertised product cannot be hard-deleted out from
    under a campaign."""

    __tablename__ = "campaign_products"

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )

    campaign: Mapped[Campaign] = relationship("Campaign", back_populates="products")
    product: Mapped[Product] = relationship("Product")

    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "product_id", name="uq_campaign_products_campaign_product"
        ),
        Index("ix_campaign_products_campaign_id", "campaign_id"),
        Index("ix_campaign_products_product_id", "product_id"),
    )
