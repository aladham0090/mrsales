"""Campaign endpoints (V1.0.0.4). Thin controllers only.

Writes are gated by `campaign:manage` (OWNER + MANAGER): a campaign spends
the store's ad budget and carries its Meta credentials. Reads require the
same permission — a campaign brief includes commercial targeting the store
would not want every employee session to enumerate.

`POST /campaigns` runs the full workflow synchronously: it verifies the
advertised products, generates ad creative from the brief via the LLM, and
returns the finished campaign (creative included) in the response.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.entitlements import StoreFeature
from app.core.enums import CampaignStatus
from app.core.permissions import Permission
from app.dependencies import (
    ClientIp,
    DbSession,
    StoreAuth,
    require_permission_and_paid_feature,
)
from app.schemas.campaign import (
    CampaignCreateRequest,
    CampaignResponse,
    CampaignStatusUpdateRequest,
    CampaignUpdateRequest,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.services.campaign_service import CampaignService

router = APIRouter(prefix="/campaigns", tags=["campaigns"], responses=ERROR_RESPONSES)


def get_campaign_service(session: DbSession) -> CampaignService:
    return CampaignService(session)


CampaignServiceDep = Annotated[CampaignService, Depends(get_campaign_service)]

# Every campaign route requires BOTH the management role (campaign:manage) and
# a paid subscription. Role is checked first: an employee gets 403
# PERMISSION_DENIED; a free-tier owner/manager gets 403 SUBSCRIPTION_REQUIRED.
_ManageAuth = Annotated[
    StoreAuth,
    Depends(
        require_permission_and_paid_feature(
            Permission.CAMPAIGN_MANAGE, StoreFeature.CAMPAIGNS
        )
    ),
]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[CampaignResponse],
    summary="Create a campaign and generate its ad from the store's brief",
)
async def create_campaign(
    payload: CampaignCreateRequest,
    service: CampaignServiceDep,
    ip: ClientIp,
    auth: _ManageAuth,
) -> dict:
    campaign = await service.create(auth, payload, ip_address=ip)
    return ok(
        CampaignResponse.from_model(campaign),
        message="Campaign created and ad generated",
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[CampaignResponse]],
    summary="List the caller's store campaigns",
)
async def list_campaigns(
    service: CampaignServiceDep,
    auth: _ManageAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    campaign_status: CampaignStatus | None = None,
) -> dict:
    rows, total = await service.list_for_store(
        auth, limit=limit, offset=offset, status=campaign_status
    )
    return ok(
        PagedResult(
            items=[CampaignResponse.from_model(c) for c in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{campaign_id}",
    response_model=SuccessResponse[CampaignResponse],
    summary="Get a campaign owned by the caller's store",
)
async def get_campaign(
    campaign_id: UUID, service: CampaignServiceDep, auth: _ManageAuth
) -> dict:
    campaign = await service.get(auth, campaign_id)
    return ok(CampaignResponse.from_model(campaign))


@router.patch(
    "/{campaign_id}",
    response_model=SuccessResponse[CampaignResponse],
    summary="Edit a campaign's brief while it is still a draft or scheduled",
)
async def update_campaign(
    campaign_id: UUID,
    payload: CampaignUpdateRequest,
    service: CampaignServiceDep,
    ip: ClientIp,
    auth: _ManageAuth,
) -> dict:
    campaign = await service.update(auth, campaign_id, payload, ip_address=ip)
    return ok(CampaignResponse.from_model(campaign), message="Campaign updated")


@router.post(
    "/{campaign_id}/regenerate",
    response_model=SuccessResponse[CampaignResponse],
    summary="Re-run ad generation against the stored brief",
)
async def regenerate_campaign_creative(
    campaign_id: UUID,
    service: CampaignServiceDep,
    ip: ClientIp,
    auth: _ManageAuth,
) -> dict:
    campaign = await service.regenerate_creative(auth, campaign_id, ip_address=ip)
    return ok(CampaignResponse.from_model(campaign), message="Ad creative regenerated")


@router.patch(
    "/{campaign_id}/status",
    response_model=SuccessResponse[CampaignResponse],
    summary="Move a campaign through its lifecycle (schedule / run / end / cancel)",
)
async def set_campaign_status(
    campaign_id: UUID,
    payload: CampaignStatusUpdateRequest,
    service: CampaignServiceDep,
    ip: ClientIp,
    auth: _ManageAuth,
) -> dict:
    campaign = await service.set_status(
        auth, campaign_id, payload.status, ip_address=ip
    )
    return ok(CampaignResponse.from_model(campaign), message="Campaign status updated")
