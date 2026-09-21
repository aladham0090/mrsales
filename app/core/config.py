"""Environment-based configuration (Section 35). No secret is ever hard-coded."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    app_name: str = "Mr.Sales"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+asyncpg://mrsales:mrsales_dev_pw@db:5432/mrsales"
    test_database_url: str = (
        "postgresql+asyncpg://mrsales:mrsales_dev_pw@db:5432/mrsales_test"
    )
    db_pool_size: int = 10
    db_max_overflow: int = 5
    db_echo: bool = False

    redis_url: str = "redis://redis:6379/0"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 14
    login_rate_limit_max_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    # Cost factor for bcrypt. 12 is the production default; test runs lower it
    # via BCRYPT_ROUNDS so a suite that hashes hundreds of passwords stays fast.
    # Never lower this outside automated tests.
    bcrypt_rounds: int = 12

    # Platform super-admin (single hardcoded identity, not a StoreUser role).
    # Powers the internal-only admin command center — never exposed to
    # customers or store owners. The hash is generated with hash_password()
    # at the deployment's configured BCRYPT_ROUNDS; there is no signup flow.
    admin_email: str = "admin@mrsales.store"
    admin_password_hash: str = ""

    # Business rules
    max_discount_percentage: Decimal = Decimal("70")
    default_currency: str = "EGP"
    chat_session_inactivity_minutes: int = 30

    # HR (V1.0.0.7 round 2, Enhance.txt item 8). Used only to convert between
    # monthly/daily/hourly when an owner enters just one of the three — never
    # to compute what someone is actually owed for a real calendar period,
    # which HrService does from the salary basis directly.
    hr_working_days_per_month: Decimal = Decimal("30")
    hr_standard_hours_per_shift: Decimal = Decimal("8")
    # A shift beyond this many hours counts the excess as overtime.
    hr_overtime_threshold_hours: Decimal = Decimal("8")
    hr_overtime_multiplier: Decimal = Decimal("1.5")

    # LLM
    llm_provider: str = "mock"
    llm_api_key: str | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model_fast: str = "gpt-4o-mini"
    llm_model_reasoning: str = "gpt-4o"
    # Not read by any code path yet — no voice pipeline exists (no STT/TTS,
    # no realtime endpoint). Held here so the value is in one place once
    # that pipeline is built.
    llm_model_voice: str | None = None
    llm_embedding_model: str = "text-embedding-3-small"
    llm_request_timeout_seconds: int = 30
    llm_max_tool_iterations: int = 6

    # AI gateway rate limiting (Section 42)
    ai_rate_limit_per_minute: int = 10
    ai_rate_limit_per_day: int = 200
    ai_rate_limit_session_max_messages: int = 100
    ai_rate_limit_unverified_per_minute: int = 4
    ai_rate_limit_unverified_per_day: int = 40
    ai_cooldown_base_seconds: int = 15
    ai_cooldown_max_seconds: int = 900
    ai_circuit_breaker_error_threshold: int = 20
    ai_circuit_breaker_window_seconds: int = 300
    ai_circuit_breaker_cooldown_seconds: int = 120

    whatsapp_provider: str = "stub"
    whatsapp_api_key: str | None = None
    whatsapp_from_number: str | None = None
    storage_url: str | None = None

    # V1.0.0.7 round 2 (Enhance.txt item 7): shared secret the owner's n8n
    # workflow presents (as `X-Connector-Webhook-Secret`) when it calls
    # `POST /connectors/inbound`. Unset means the route is disabled — an
    # inbound webhook accepting unauthenticated writes by default would let
    # anyone forge messages "from" a store's connector.
    connector_webhook_secret: str | None = None

    cors_allow_origins: str = "http://localhost:3000"
    max_request_body_bytes: int = 6 * 1024 * 1024

    # Product photo uploads (Enhance.txt follow-up): self-hosted on local
    # disk, not third-party object storage. Files live under
    # `{product_upload_dir}/{store_id}/{product_id}/{uuid}.{ext}` and are
    # served back out by product_routes.serve_product_image — never by
    # nginx directly, so this path need not be web-server-reachable.
    product_upload_dir: str = "uploads/products"
    product_image_max_bytes: int = 5 * 1024 * 1024

    # Payment-photo-verification round: same self-hosted-disk convention as
    # product photos, its own directory since these are customer payment
    # receipts, not catalog content.
    payment_photo_upload_dir: str = "uploads/payment_photos"
    payment_photo_max_bytes: int = 5 * 1024 * 1024
    # Optional pre-step before the LLM examines a payment photo: Google
    # Cloud Vision OCR extracts raw text first, which is included alongside
    # the image in the LLM call. Off by default — the LLM already accepts
    # the image directly and can read it without OCR — so this works with
    # zero configuration; a key can be dropped in later purely to improve
    # extraction accuracy on hard-to-read photos, with no flow change.
    google_vision_api_key: str | None = None

    # Google Sign-In (Section: OAuth). The mobile app's OAuth client ID -
    # every Google ID token we accept must have been issued for this audience.
    google_oauth_client_id: str = (
        "767966947644-cp28arn9lhv2imcii0s9jf482s03v0s6.apps.googleusercontent.com"
    )

    @field_validator("jwt_secret")
    @classmethod
    def _reject_default_secret_in_production(cls, value: str, info) -> str:
        # Best-effort guard; app_env may not be parsed yet, so also checked at startup.
        if not value or len(value) < 8:
            raise ValueError("JWT_SECRET must be set and reasonably long")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allow_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    def validate_for_production(self) -> None:
        """Fail fast rather than run production on a development secret."""
        if self.is_production:
            if self.jwt_secret in {"change-me", "dev-only-insecure-secret-change-in-production"}:
                raise RuntimeError("Refusing to start production with a default JWT_SECRET")
            if self.debug:
                raise RuntimeError("DEBUG must be false in production")
            if self.bcrypt_rounds < 12:
                raise RuntimeError("BCRYPT_ROUNDS must be >= 12 in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
