"""Domain enumerations. Single source of truth shared by models and schemas."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    PLATFORM_ADMIN = "PLATFORM_ADMIN"
    STORE_OWNER = "STORE_OWNER"
    STORE_MANAGER = "STORE_MANAGER"
    STORE_EMPLOYEE = "STORE_EMPLOYEE"
    CUSTOMER = "CUSTOMER"


class AuthContextType(StrEnum):
    """Section 6: a token carries exactly one of these, never both."""

    CUSTOMER = "customer"
    STORE_USER = "store_user"


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"


class StoreStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DEACTIVATED = "DEACTIVATED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"


class DiscountType(StrEnum):
    PERCENTAGE = "PERCENTAGE"
    FIXED_AMOUNT = "FIXED_AMOUNT"


class ChatSessionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"
    EXPIRED = "EXPIRED"
    TRANSFERRED = "TRANSFERRED"


class SenderType(StrEnum):
    CUSTOMER = "CUSTOMER"
    AI_AGENT = "AI_AGENT"
    STORE = "STORE"
    SYSTEM = "SYSTEM"


class MessageType(StrEnum):
    TEXT = "TEXT"
    VOICE = "VOICE"
    SYSTEM_EVENT = "SYSTEM_EVENT"


class OrderStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    PROCESSING = "PROCESSING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class SubscriptionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    TRIALING = "TRIALING"


class AuditAction(StrEnum):
    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    CUSTOMER_REGISTERED = "CUSTOMER_REGISTERED"
    STORE_REGISTERED = "STORE_REGISTERED"
    PRODUCT_CREATED = "PRODUCT_CREATED"
    PRODUCT_UPDATED = "PRODUCT_UPDATED"
    PRODUCT_DEACTIVATED = "PRODUCT_DEACTIVATED"
    DISCOUNT_CREATED = "DISCOUNT_CREATED"
    DISCOUNT_UPDATED = "DISCOUNT_UPDATED"
    DISCOUNT_STEP_ADVANCED = "DISCOUNT_STEP_ADVANCED"
    STORE_STATUS_CHANGED = "STORE_STATUS_CHANGED"
    USER_PERMISSION_CHANGED = "USER_PERMISSION_CHANGED"
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_STATUS_CHANGED = "ORDER_STATUS_CHANGED"
    SUBSCRIPTION_CHANGED = "SUBSCRIPTION_CHANGED"
    WHATSAPP_HANDOFF = "WHATSAPP_HANDOFF"
    AI_RATE_LIMITED = "AI_RATE_LIMITED"


class LLMModelRole(StrEnum):
    """Section 43: cheap model for cheap work."""

    FAST = "fast"
    REASONING = "reasoning"
