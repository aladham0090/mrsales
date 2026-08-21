"""Checkout preview endpoint (Section 46). Thin controller only.

`PricingService` is the single source of truth for money in the system; this
route is the one place a client can ask for a price without placing an order.
Client-submitted amounts are never trusted: the request carries only product
ids and quantities (Section 13 / 16).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import DbSession
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.pricing import CartPriceRequest, PriceQuote
from app.services.pricing_service import PricingService

router = APIRouter(prefix="/pricing", tags=["pricing"], responses=ERROR_RESPONSES)


def get_pricing_service(session: DbSession) -> PricingService:
    return PricingService(session)


PricingServiceDep = Annotated[PricingService, Depends(get_pricing_service)]


@router.post(
    "/quote",
    response_model=SuccessResponse[PriceQuote],
    summary="Price a cart without placing an order",
    description=(
        "Public checkout-preview endpoint. Every money figure is computed "
        "server-side; the request carries only product ids and quantities."
    ),
)
async def quote_cart(payload: CartPriceRequest, service: PricingServiceDep) -> dict:
    quote = await service.quote_cart(
        store_id=payload.store_id,
        items=payload.items,
        delivery_requested=payload.delivery_requested,
        session_id=payload.session_id,
    )
    return ok(quote)
