"""Delivery settings endpoints (Section 13). Thin controllers only.

The client never sends a fee or a total; the fee formula lives once in
`PricingService` (Section 46). `DeliveryService.quote` mirrors that same rule
for a store-configuration preview outside of a full cart quote.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.permissions import Permission
from app.dependencies import DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.delivery import DeliveryQuoteResponse, DeliverySettingsRequest, DeliverySettingsResponse
from app.services.delivery_service import DeliveryService

router = APIRouter(prefix="/delivery", tags=["delivery"], responses=ERROR_RESPONSES)


def get_delivery_service(session: DbSession) -> DeliveryService:
    return DeliveryService(session)


DeliveryServiceDep = Annotated[DeliveryService, Depends(get_delivery_service)]


# --- public / customer read path ----------------------------------------


@router.get(
    "/store/{store_id}/quote",
    response_model=SuccessResponse[DeliveryQuoteResponse],
    summary="Preview the delivery fee for a given order value",
)
async def quote_delivery(
    store_id: UUID, order_net_amount: Decimal, service: DeliveryServiceDep
) -> dict:
    quote = await service.quote(store_id, order_net_amount=order_net_amount)
    return ok(quote)


# --- store-side settings --------------------------------------------------


@router.put(
    "/settings",
    response_model=SuccessResponse[DeliverySettingsResponse],
    summary="Create or update the caller's store delivery settings",
)
async def upsert_delivery_settings(
    payload: DeliverySettingsRequest,
    service: DeliveryServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.DELIVERY_WRITE))
    ],
) -> dict:
    settings = await service.upsert_settings(auth, payload)
    return ok(
        DeliverySettingsResponse.model_validate(settings),
        message="Delivery settings saved",
    )


@router.get(
    "/settings",
    response_model=SuccessResponse[DeliverySettingsResponse | None],
    summary="Get the caller's store delivery settings",
)
async def get_delivery_settings(service: DeliveryServiceDep, auth: StoreAuth) -> dict:
    settings = await service.get_settings(auth)
    return ok(
        DeliverySettingsResponse.model_validate(settings) if settings else None
    )
