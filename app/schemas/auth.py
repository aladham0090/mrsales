"""Authentication API contracts (Section 19 / 28).

Two separate registration and login flows, because a token carries exactly one
identity context (Section 6). There is deliberately no single "login" endpoint
that guesses which context the caller wants.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.enums import AuthContextType, Role


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class _CredentialsMixin(_StrictModel):
    email: EmailStr
    # Strength rules live in core.security.validate_password_strength so there is
    # a single source of truth; length bounds here are just a cheap early reject.
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.strip().lower()


class CustomerRegisterRequest(_CredentialsMixin):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, min_length=5, max_length=32)
    address: str | None = Field(default=None, max_length=1000)


class StoreRegisterRequest(_CredentialsMixin):
    store_name: str = Field(min_length=2, max_length=200)
    owner_name: str = Field(min_length=2, max_length=200)
    store_phone: str | None = Field(default=None, min_length=5, max_length=32)
    whatsapp_number: str | None = Field(default=None, min_length=5, max_length=32)
    phone: str | None = Field(default=None, min_length=5, max_length=32)
    description: str | None = Field(default=None, max_length=2000)


class LoginRequest(_StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def _lowercase_email(cls, value: str) -> str:
        return value.strip().lower()


class StoreLoginRequest(LoginRequest):
    """`store_id` selects which membership to authenticate for.

    This is NOT an authorization input: the server verifies the caller actually
    has an active membership in that store before minting a token (Section 29).
    When omitted, the single active membership is used; ambiguity is an error.
    """

    store_id: uuid.UUID | None = None


class GoogleAuthRequest(_StrictModel):
    """Body for `/auth/customer/google` and `/auth/store/google`.

    `id_token` is the Google-issued JWT from the app's `google_sign_in`
    flow; the server verifies its signature and audience before trusting
    any claim inside it (Section: OAuth).
    """

    id_token: str = Field(min_length=10, max_length=4096)


class StoreGoogleAuthRequest(GoogleAuthRequest):
    """A brand-new store still needs a store name even when signing up with
    Google, since Google only supplies a personal name and email."""

    store_name: str | None = Field(default=None, min_length=2, max_length=200)


class ChangePasswordRequest(_StrictModel):
    """Body for `POST /auth/me/password`. `new_password` strength is checked
    server-side by `validate_password_strength`; the bounds here are a cheap
    early reject, matching `_CredentialsMixin`."""

    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)


class RefreshRequest(_StrictModel):
    refresh_token: str = Field(min_length=10, max_length=4096)


class LogoutRequest(_StrictModel):
    refresh_token: str | None = Field(default=None, max_length=4096)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    context: AuthContextType
    role: Role


class AccessTokenOnly(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    context: AuthContextType
    role: Role


class CustomerIdentity(BaseModel):
    user_id: uuid.UUID
    customer_id: uuid.UUID
    email: str
    first_name: str
    last_name: str | None = None
    is_verified: bool


class StoreIdentity(BaseModel):
    user_id: uuid.UUID
    store_id: uuid.UUID
    store_user_id: uuid.UUID
    store_name: str
    email: str
    role: Role
    is_verified: bool


class CustomerAuthResult(BaseModel):
    tokens: TokenPair
    identity: CustomerIdentity


class StoreAuthResult(BaseModel):
    tokens: TokenPair
    identity: StoreIdentity


class StoreMembershipSummary(BaseModel):
    store_id: uuid.UUID
    store_name: str
    role: Role
