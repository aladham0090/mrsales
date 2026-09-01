"""CampaignService — the campaign workflow (V1.0.0.4).

`create` is the workflow: take the store's brief, verify every advertised
product is the store's own active product, generate ad creative from the
brief with the LLM, persist the campaign + its product links + the creative,
audit it, and commit — all in one transaction.

Money and secrets discipline:
- `daily_budget` is stored as given (it is the store's own ad spend, not a
  charge Mr.Sales computes), but it is validated > 0 by the schema and a DB
  check constraint.
- `meta_api_key` is written to its own column and never read back into a
  response or an audit entry.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.campaign_ad_writer import CampaignAdWriter, CampaignBrief
from app.ai.providers.base import LLMProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.config import settings
from app.core.enums import AuditAction, CampaignStatus
from app.core.exceptions import (
    BusinessRuleException,
    NotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.campaign import Campaign
from app.repositories.audit_repository import AuditRepository
from app.repositories.campaign_repository import CampaignRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.campaign import (
    CampaignCreateRequest,
    CampaignUpdateRequest,
)

# Editing the brief is only meaningful before the campaign is live.
_EDITABLE_STATUSES = frozenset(
    {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED}
)
# Status transitions the store may drive directly.
_ALLOWED_STATUS_TRANSITIONS: dict[CampaignStatus, frozenset[CampaignStatus]] = {
    CampaignStatus.DRAFT: frozenset(
        {CampaignStatus.SCHEDULED, CampaignStatus.RUNNING, CampaignStatus.CANCELLED}
    ),
    CampaignStatus.SCHEDULED: frozenset(
        {CampaignStatus.RUNNING, CampaignStatus.CANCELLED}
    ),
    CampaignStatus.RUNNING: frozenset(
        {CampaignStatus.ENDED, CampaignStatus.CANCELLED}
    ),
    CampaignStatus.ENDED: frozenset(),
    CampaignStatus.CANCELLED: frozenset(),
}


class CampaignNotFoundException(NotFoundException):
    error_code = "CAMPAIGN_NOT_FOUND"
    default_message = "Campaign was not found"


def _default_ad_provider() -> LLMProvider:
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    return OpenAICompatibleProvider()


class CampaignService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        ad_writer: CampaignAdWriter | None = None,
    ) -> None:
        self._session = session
        self._campaigns = CampaignRepository(session)
        self._products = ProductRepository(session)
        self._audit = AuditRepository(session)
        self._ad_writer = ad_writer or CampaignAdWriter(_default_ad_provider())

    # --- the workflow: create + generate ----------------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: CampaignCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Campaign:
        store_id = auth.require_store_id()
        products = await self._resolve_owned_products(store_id, payload.product_ids)

        brief = self._brief_from(
            store_name=await self._store_name(store_id),
            product_lines=[
                f"{p.name} - {p.price} {p.currency}" for p in products
            ],
            daily_budget=payload.daily_budget,
            currency=payload.currency,
            target_audience=payload.target_audience,
            duration_days=payload.duration_days,
            facebook_page=payload.facebook_page,
            instagram_page=payload.instagram_page,
            tiktok_page=payload.tiktok_page,
            whatsapp_business_number=payload.whatsapp_business_number,
        )
        generated = await self._ad_writer.write(brief)

        now = datetime.now(timezone.utc)
        campaign = Campaign(
            store_id=store_id,
            name=(payload.name or self._auto_name(products, now)).strip(),
            status=CampaignStatus.DRAFT,
            daily_budget=payload.daily_budget,
            currency=payload.currency,
            target_audience=payload.target_audience,
            duration_days=payload.duration_days,
            facebook_page=payload.facebook_page,
            instagram_page=payload.instagram_page,
            tiktok_page=payload.tiktok_page,
            whatsapp_business_number=payload.whatsapp_business_number,
            meta_api_key=payload.meta_api_key or None,
            ad_creative=generated.creative.model_dump(),
            creative_model=generated.model,
            creative_generated_at=now,
        )
        self._campaigns.add(campaign)
        await self._session.flush()
        await self._campaigns.replace_products(campaign.id, [p.id for p in products])

        await self._audit.record(
            action=AuditAction.CAMPAIGN_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="campaign",
            entity_id=campaign.id,
            metadata={
                "product_count": len(products),
                "daily_budget": str(payload.daily_budget),
                "currency": payload.currency,
                "duration_days": payload.duration_days,
                "creative_model": generated.model,
                "has_meta_key": bool(payload.meta_api_key),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._reload(campaign.id, store_id)

    async def regenerate_creative(
        self,
        auth: AuthContext,
        campaign_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> Campaign:
        """Re-run only the generation step against the stored brief."""
        store_id = auth.require_store_id()
        campaign = await self._get_owned(campaign_id, store_id)
        if campaign.status not in _EDITABLE_STATUSES:
            raise BusinessRuleException(
                "Ad creative can only be regenerated while the campaign is a "
                "draft or scheduled",
                error_code="CAMPAIGN_NOT_EDITABLE",
            )

        products = list(campaign.products)
        brief = self._brief_from(
            store_name=await self._store_name(store_id),
            product_lines=[
                f"{cp.product.name} - {cp.product.price} {cp.product.currency}"
                for cp in products
            ],
            daily_budget=campaign.daily_budget,
            currency=campaign.currency,
            target_audience=campaign.target_audience,
            duration_days=campaign.duration_days,
            facebook_page=campaign.facebook_page,
            instagram_page=campaign.instagram_page,
            tiktok_page=campaign.tiktok_page,
            whatsapp_business_number=campaign.whatsapp_business_number,
        )
        generated = await self._ad_writer.write(brief)
        now = datetime.now(timezone.utc)
        await self._campaigns.update_fields(
            campaign,
            {
                "ad_creative": generated.creative.model_dump(),
                "creative_model": generated.model,
                "creative_generated_at": now,
            },
        )
        await self._audit.record(
            action=AuditAction.CAMPAIGN_CREATIVE_REGENERATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="campaign",
            entity_id=campaign.id,
            metadata={"creative_model": generated.model},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._reload(campaign.id, store_id)

    # --- edits ----------------------------------------------------------------

    async def update(
        self,
        auth: AuthContext,
        campaign_id: uuid.UUID,
        payload: CampaignUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Campaign:
        store_id = auth.require_store_id()
        campaign = await self._get_owned(campaign_id, store_id)
        if campaign.status not in _EDITABLE_STATUSES:
            raise BusinessRuleException(
                "This campaign can no longer be edited",
                error_code="CAMPAIGN_NOT_EDITABLE",
            )

        values: dict[str, object] = {}
        for field in (
            "name",
            "daily_budget",
            "currency",
            "target_audience",
            "duration_days",
            "facebook_page",
            "instagram_page",
            "tiktok_page",
            "whatsapp_business_number",
        ):
            new = getattr(payload, field)
            if new is not None:
                values[field] = new
        if payload.meta_api_key is not None:
            # Empty string clears it; any other value replaces it.
            values["meta_api_key"] = payload.meta_api_key or None

        if payload.product_ids is not None:
            products = await self._resolve_owned_products(
                store_id, payload.product_ids
            )
            await self._campaigns.replace_products(
                campaign.id, [p.id for p in products]
            )

        if values:
            await self._campaigns.update_fields(campaign, values)

        await self._audit.record(
            action=AuditAction.CAMPAIGN_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="campaign",
            entity_id=campaign.id,
            metadata={
                "changed_fields": sorted(values.keys())
                + (["product_ids"] if payload.product_ids is not None else []),
                "has_meta_key": campaign.has_meta_key,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._reload(campaign.id, store_id)

    async def set_status(
        self,
        auth: AuthContext,
        campaign_id: uuid.UUID,
        new_status: CampaignStatus,
        *,
        ip_address: str | None = None,
    ) -> Campaign:
        store_id = auth.require_store_id()
        campaign = await self._get_owned(campaign_id, store_id)
        allowed = _ALLOWED_STATUS_TRANSITIONS.get(campaign.status, frozenset())
        if new_status not in allowed:
            raise BusinessRuleException(
                f"Cannot move a campaign from {campaign.status.value} to "
                f"{new_status.value}",
                error_code="INVALID_CAMPAIGN_TRANSITION",
                details={"from": campaign.status.value, "to": new_status.value},
            )

        now = datetime.now(timezone.utc)
        values: dict[str, object] = {"status": new_status}
        if new_status is CampaignStatus.RUNNING and campaign.starts_at is None:
            values["starts_at"] = now
            values["ends_at"] = now.replace(microsecond=0) + _days(
                campaign.duration_days
            )
        if new_status is CampaignStatus.ENDED and campaign.ends_at is None:
            values["ends_at"] = now
        await self._campaigns.update_fields(campaign, values)

        action = (
            AuditAction.CAMPAIGN_CANCELLED
            if new_status is CampaignStatus.CANCELLED
            else AuditAction.CAMPAIGN_UPDATED
        )
        await self._audit.record(
            action=action,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="campaign",
            entity_id=campaign.id,
            metadata={"new_status": new_status.value},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._reload(campaign.id, store_id)

    # --- reads ----------------------------------------------------------------

    async def get(self, auth: AuthContext, campaign_id: uuid.UUID) -> Campaign:
        return await self._get_owned(campaign_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: CampaignStatus | None = None,
    ) -> tuple[Sequence[Campaign], int]:
        store_id = auth.require_store_id()
        rows = await self._campaigns.list_for_store_loaded(
            store_id, limit=limit, offset=offset, status=status
        )
        total = await self._campaigns.count_for_store_filtered(
            store_id, status=status
        )
        return rows, total

    # --- internals ----------------------------------------------------------

    async def _resolve_owned_products(
        self, store_id: uuid.UUID, product_ids: Sequence[uuid.UUID]
    ) -> list:
        unique_ids = list(dict.fromkeys(product_ids))
        resolved = []
        for product_id in unique_ids:
            product = await self._products.get_for_store(product_id, store_id)
            if product is None or not product.is_active:
                raise ValidationException(
                    "Every advertised product must be one of your own active "
                    "products",
                    error_code="CAMPAIGN_PRODUCT_INVALID",
                    details={"product_id": str(product_id)},
                )
            resolved.append(product)
        return resolved

    async def _store_name(self, store_id: uuid.UUID) -> str:
        from app.models.store import Store

        store = await self._session.get(Store, store_id)
        return store.name if store is not None else "the store"

    async def _get_owned(
        self, campaign_id: uuid.UUID, store_id: uuid.UUID
    ) -> Campaign:
        campaign = await self._campaigns.get_for_store_loaded(campaign_id, store_id)
        if campaign is None:
            raise CampaignNotFoundException()
        return campaign

    async def _reload(
        self, campaign_id: uuid.UUID, store_id: uuid.UUID
    ) -> Campaign:
        campaign = await self._campaigns.get_for_store_loaded(campaign_id, store_id)
        assert campaign is not None  # just written in this transaction
        return campaign

    @staticmethod
    def _brief_from(
        *,
        store_name: str,
        product_lines: list[str],
        daily_budget: Decimal,
        currency: str,
        target_audience: str,
        duration_days: int,
        facebook_page: str | None,
        instagram_page: str | None,
        tiktok_page: str | None,
        whatsapp_business_number: str | None,
    ) -> CampaignBrief:
        channels: list[str] = []
        if facebook_page:
            channels.append("Facebook")
        if instagram_page:
            channels.append("Instagram")
        if tiktok_page:
            channels.append("TikTok")
        if whatsapp_business_number:
            channels.append("WhatsApp")
        return CampaignBrief(
            store_name=store_name,
            product_lines=product_lines,
            daily_budget=str(daily_budget),
            currency=currency,
            target_audience=target_audience,
            duration_days=duration_days,
            channels=channels,
        )

    @staticmethod
    def _auto_name(products: list, when: datetime) -> str:
        head = products[0].name if products else "Store"
        suffix = f" +{len(products) - 1} more" if len(products) > 1 else ""
        return f"{head}{suffix} - {when:%b %d}"


def _days(n: int):
    from datetime import timedelta

    return timedelta(days=n)
