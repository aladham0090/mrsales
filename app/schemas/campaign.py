"""Campaign API contracts (V1.0.0.4).

The request mirrors the store's form 1:1. The response deliberately omits
``meta_api_key`` — that field never leaves the server. ``has_meta_key`` tells
the client whether credentials are on file without exposing them.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import CampaignStatus


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# Placeholder the Flutter form shows in the target-audience field. Kept here
# so the client and any docs stay in sync with one source.
TARGET_AUDIENCE_PLACEHOLDER = (
    "e.g. Women 25-40 in Cairo & Giza, interested in skincare and wellness, "
    "who shop online"
)


class CampaignCreateRequest(_StrictModel):
    """`store_id` is absent by design — it comes from the authenticated token.

    `product_ids` must be a non-empty set of the caller's own active products;
    ownership is verified server-side in `CampaignService`.
    """

    name: str | None = Field(default=None, max_length=200)
    product_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    daily_budget: Decimal = Field(gt=0, le=Decimal("9999999999"))
    currency: str = Field(default="EGP", min_length=3, max_length=3)
    target_audience: str = Field(min_length=1, max_length=2000)
    duration_days: int = Field(ge=1, le=3650)
    facebook_page: str | None = Field(default=None, max_length=500)
    instagram_page: str | None = Field(default=None, max_length=500)
    tiktok_page: str | None = Field(default=None, max_length=500)
    whatsapp_business_number: str | None = Field(default=None, max_length=32)
    meta_api_key: str | None = Field(default=None, max_length=512)


class CampaignUpdateRequest(_StrictModel):
    """Partial edit of a campaign's brief while it is still DRAFT/SCHEDULED.

    `product_ids`, when present, replaces the advertised set wholesale.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    product_ids: list[uuid.UUID] | None = Field(
        default=None, min_length=1, max_length=50
    )
    daily_budget: Decimal | None = Field(default=None, gt=0, le=Decimal("9999999999"))
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    target_audience: str | None = Field(default=None, min_length=1, max_length=2000)
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    facebook_page: str | None = Field(default=None, max_length=500)
    instagram_page: str | None = Field(default=None, max_length=500)
    tiktok_page: str | None = Field(default=None, max_length=500)
    whatsapp_business_number: str | None = Field(default=None, max_length=32)
    meta_api_key: str | None = Field(default=None, max_length=512)


class CampaignStatusUpdateRequest(_StrictModel):
    status: CampaignStatus


class AdCreative(BaseModel):
    """The workflow's output — an ad written from the store's brief."""

    headline: str
    primary_text: str
    description: str
    call_to_action: str
    targeting_summary: str
    hashtags: list[str] = Field(default_factory=list)


class CampaignProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: uuid.UUID
    name: str
    price: Decimal
    currency: str


class CampaignResponse(BaseModel):
    """Note the absence of `meta_api_key` — intentional and load-bearing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    status: CampaignStatus
    daily_budget: Decimal
    currency: str
    target_audience: str
    duration_days: int
    facebook_page: str | None
    instagram_page: str | None
    tiktok_page: str | None
    whatsapp_business_number: str | None
    has_meta_key: bool
    starts_at: datetime | None
    ends_at: datetime | None
    ad_creative: AdCreative | None
    creative_model: str | None
    creative_generated_at: datetime | None
    products: list[CampaignProductSummary]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, campaign: object) -> "CampaignResponse":
        """Build from a `Campaign` ORM row whose `products` (and each link's
        `product`) are already loaded. Resolves the `CampaignProduct` links
        into flat product summaries and never touches `meta_api_key`."""
        return cls(
            id=campaign.id,
            store_id=campaign.store_id,
            name=campaign.name,
            status=campaign.status,
            daily_budget=campaign.daily_budget,
            currency=campaign.currency,
            target_audience=campaign.target_audience,
            duration_days=campaign.duration_days,
            facebook_page=campaign.facebook_page,
            instagram_page=campaign.instagram_page,
            tiktok_page=campaign.tiktok_page,
            whatsapp_business_number=campaign.whatsapp_business_number,
            has_meta_key=campaign.has_meta_key,
            starts_at=campaign.starts_at,
            ends_at=campaign.ends_at,
            ad_creative=(
                AdCreative(**campaign.ad_creative)
                if campaign.ad_creative
                else None
            ),
            creative_model=campaign.creative_model,
            creative_generated_at=campaign.creative_generated_at,
            products=[
                CampaignProductSummary(
                    product_id=link.product.id,
                    name=link.product.name,
                    price=link.product.price,
                    currency=link.product.currency,
                )
                for link in campaign.products
            ],
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
        )
