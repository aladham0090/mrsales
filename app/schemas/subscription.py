"""Subscription API contracts — Section 17."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import StoreTier, SubscriptionStatus


class SubscribeRequest(BaseModel):
    """Plan is chosen by code; pricing comes from the plan row, never the client."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    plan_code: str = Field(min_length=1, max_length=64)


class SubscriptionPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str | None
    price: Decimal
    currency: str
    billing_period_days: int


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    plan_id: uuid.UUID
    plan_code: str
    plan_name: str
    plan_price: Decimal
    plan_currency: str
    status: SubscriptionStatus
    start_at: datetime
    end_at: datetime | None
    renewal_at: datetime | None


class EntitlementsResponse(BaseModel):
    """What `GET /stores/me/entitlements` returns (V1.0.0.4).

    `tier` is derived, never stored: PAID when the store has a live
    subscription, FREE otherwise. `features` is the allow-list of
    store-drawer feature keys the client uses to hide tiles; the server also
    enforces it on the endpoints themselves.
    """

    tier: StoreTier
    features: list[str]
