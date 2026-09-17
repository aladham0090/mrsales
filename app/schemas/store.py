"""Store API contracts — Sections 7, 8."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.enums import Role, StoreStatus


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StoreUpdateRequest(_StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    owner_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=5, max_length=32)
    whatsapp_number: str | None = Field(default=None, min_length=5, max_length=32)
    business_category: str | None = Field(default=None, max_length=100)
    portfolio_notes: str | None = Field(default=None, max_length=4000)
    cancellation_window_days: int | None = Field(default=None, gt=0, le=3650)


class StoreStatusChangeRequest(_StrictModel):
    """Platform-level action (Section 7): only PLATFORM_ADMIN may call it."""

    status: StoreStatus
    reason: str | None = Field(default=None, max_length=1000)


class StoreDeactivateRequest(_StrictModel):
    reason: str | None = Field(default=None, max_length=1000)


class StoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    owner_name: str
    email: str | None
    phone: str | None
    whatsapp_number: str | None
    business_category: str | None
    portfolio_notes: str | None
    cancellation_window_days: int | None
    status: StoreStatus
    is_active: bool
    is_verified: bool
    deactivated_at: datetime | None
    created_at: datetime


class PublicStoreResponse(BaseModel):
    """Customer/AI view. `whatsapp_number` is exposed only through the controlled
    handoff service (Section 27), never in a plain store listing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    business_category: str | None
    portfolio_notes: str | None
    is_verified: bool


class StoreUserInviteRequest(_StrictModel):
    """Adds an existing platform user to the caller's store."""

    email: EmailStr
    role: Role = Field(description="Role within this store; CUSTOMER is not valid here")


class StoreUserRoleChangeRequest(_StrictModel):
    role: Role


class StoreUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
