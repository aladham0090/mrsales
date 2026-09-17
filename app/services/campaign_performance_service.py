"""CampaignPerformanceService — SQL reporting round, report #12.

`Campaign` (campaign_service.py) owns the brief-and-creative workflow.
Performance reporting is a separate, much simpler concern — manually
recording what a campaign actually did — so it gets its own small service
rather than growing CampaignService further.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.security import AuthContext
from app.models.campaign_performance import CampaignPerformance
from app.repositories.audit_repository import AuditRepository
from app.repositories.campaign_repository import CampaignRepository
from app.schemas.business_report import (
    CampaignPerformanceCreateRequest,
    CampaignPerformanceListResponse,
    CampaignPerformanceResponse,
)
from app.services.campaign_service import CampaignNotFoundException

_ZERO = Decimal("0")


def _roas(revenue: Decimal, spend: Decimal) -> Decimal | None:
    if spend <= _ZERO:
        return None
    return (revenue / spend).quantize(Decimal("0.01"))


class CampaignPerformanceService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._campaigns = CampaignRepository(session)
        self._audit = AuditRepository(session)

    async def record(
        self,
        auth: AuthContext,
        campaign_id: uuid.UUID,
        payload: CampaignPerformanceCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> CampaignPerformance:
        store_id = auth.require_store_id()
        campaign = await self._campaigns.get_for_store_loaded(campaign_id, store_id)
        if campaign is None:
            raise CampaignNotFoundException()

        entry = CampaignPerformance(
            campaign_id=campaign.id,
            reported_on=payload.reported_on,
            amount_spent=payload.amount_spent,
            leads=payload.leads,
            conversions=payload.conversions,
            attributed_revenue=payload.attributed_revenue,
            reported_by_user_id=auth.user_id,
        )
        self._session.add(entry)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.CAMPAIGN_PERFORMANCE_RECORDED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="campaign",
            entity_id=campaign.id,
            metadata={
                "reported_on": payload.reported_on.isoformat(),
                "amount_spent": str(payload.amount_spent),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return entry

    async def list_for_campaign(
        self, auth: AuthContext, campaign_id: uuid.UUID
    ) -> CampaignPerformanceListResponse:
        store_id = auth.require_store_id()
        campaign = await self._campaigns.get_for_store_loaded(campaign_id, store_id)
        if campaign is None:
            raise CampaignNotFoundException()

        stmt = (
            select(CampaignPerformance)
            .where(CampaignPerformance.campaign_id == campaign_id)
            .order_by(CampaignPerformance.reported_on.desc())
        )
        result = await self._session.execute(stmt)
        rows = list(result.scalars().all())

        total_spent = sum((r.amount_spent for r in rows), _ZERO)
        total_revenue = sum((r.attributed_revenue for r in rows), _ZERO)

        return CampaignPerformanceListResponse(
            campaign_id=campaign_id,
            currency=campaign.currency,
            total_spent=total_spent,
            total_attributed_revenue=total_revenue,
            overall_roas=_roas(total_revenue, total_spent),
            entries=[
                CampaignPerformanceResponse(
                    id=r.id,
                    campaign_id=r.campaign_id,
                    reported_on=r.reported_on,
                    amount_spent=r.amount_spent,
                    leads=r.leads,
                    conversions=r.conversions,
                    attributed_revenue=r.attributed_revenue,
                    roas=_roas(r.attributed_revenue, r.amount_spent),
                )
                for r in rows
            ],
        )
