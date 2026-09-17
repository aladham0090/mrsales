"""Domain enumerations. Single source of truth shared by models and schemas."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    PLATFORM_ADMIN = "PLATFORM_ADMIN"
    STORE_OWNER = "STORE_OWNER"
    STORE_MANAGER = "STORE_MANAGER"
    STORE_EMPLOYEE = "STORE_EMPLOYEE"
    # V1.0.0.5: a courier attached to one store. Lowest store-side tier — it
    # is deliberately NOT a superset of STORE_EMPLOYEE (no product/POS access);
    # it only sees and works the store's delivery dispatch queue.
    STORE_DELIVERY_AGENT = "STORE_DELIVERY_AGENT"
    CUSTOMER = "CUSTOMER"


class AuthContextType(StrEnum):
    """Section 6: a token carries exactly one of these, never both."""

    CUSTOMER = "customer"
    STORE_USER = "store_user"
    # Admin dashboard round: the single hardcoded platform-operator identity
    # (settings.admin_email / admin_password_hash) — not a `store_users` row,
    # carries no customer_id/store_id, and is never reachable through the
    # customer/store login endpoints.
    PLATFORM_ADMIN = "platform_admin"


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


class StoreTier(StrEnum):
    """Effective subscription tier of a store (V1.0.0.4).

    Not a stored column: derived by ``SubscriptionService.get_effective_tier``
    — a store with no live (ACTIVE/TRIALING, in-window) subscription is FREE,
    otherwise PAID. Gates which store-drawer features are visible and which
    store endpoints are callable.
    """

    FREE = "FREE"
    PAID = "PAID"


class CampaignStatus(StrEnum):
    """Lifecycle of a store advertising campaign (V1.0.0.4).

    DRAFT      — created, ad creative generated, not yet launched.
    SCHEDULED  — a start date is set but it has not begun.
    RUNNING    — currently within its run window.
    ENDED      — run window has elapsed.
    CANCELLED  — stopped by the store before its natural end.
    """

    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    RUNNING = "RUNNING"
    ENDED = "ENDED"
    CANCELLED = "CANCELLED"


class PosOrderStatus(StrEnum):
    """In-store point-of-sale order lifecycle (V1.0.0.4).

    Distinct from `OrderStatus` — a POS sale never enters the delivery state
    machine. PENDING covers a card order sitting on the (stub) payment page;
    a cash or wallet order goes straight to COMPLETED on confirm. VOIDED is a
    completed sale reversed by the store (compensating cash movement + restock).
    """

    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    VOIDED = "VOIDED"


class PaymentMethod(StrEnum):
    """How an in-store POS order was (or will be) paid (V1.0.0.4)."""

    CASH = "CASH"
    CARD = "CARD"
    WALLET_INSTAPAY = "WALLET_INSTAPAY"
    WALLET_VODAFONE = "WALLET_VODAFONE"


class CashMovementDirection(StrEnum):
    IN = "IN"
    OUT = "OUT"


class CashMovementSource(StrEnum):
    """What produced a `store_cash_movements` row (V1.0.0.4)."""

    POS_SALE = "POS_SALE"
    POS_VOID = "POS_VOID"


class ShiftStatus(StrEnum):
    """An employee point-of-sale shift (V1.0.0.5).

    RUNNING — opened from the Create Order screen, still counting.
    ENDED   — closed by the employee; the report snapshot is frozen.
    """

    RUNNING = "RUNNING"
    ENDED = "ENDED"


class DispatchStatus(StrEnum):
    """Lifecycle of a delivery dispatch handed to a store's couriers
    (V1.0.0.5). A dispatch is created automatically when a customer places a
    delivery order.

    PENDING    — created, on the store's queue, unclaimed.
    CLAIMED    — a delivery agent has taken it.
    PICKED_UP  — the agent has the goods and is en route.
    DELIVERED  — handed to the customer.
    CANCELLED  — the order was cancelled before delivery.
    """

    PENDING = "PENDING"
    CLAIMED = "CLAIMED"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class SubscriptionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    TRIALING = "TRIALING"


class PurchaseOrderStatus(StrEnum):
    DRAFT = "DRAFT"
    SENT = "SENT"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"


class PurchaseOrderPaymentStatus(StrEnum):
    UNPAID = "UNPAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    # Derived: due_date has passed while remaining_amount is still > 0.
    OVERDUE = "OVERDUE"


class StockMovementReason(StrEnum):
    PURCHASE_RECEIVED = "PURCHASE_RECEIVED"
    ORDER_SOLD = "ORDER_SOLD"
    MANUAL_ADJUSTMENT = "MANUAL_ADJUSTMENT"
    RETURN_RESTOCK = "RETURN_RESTOCK"


class AuditAction(StrEnum):
    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    CUSTOMER_REGISTERED = "CUSTOMER_REGISTERED"
    STORE_REGISTERED = "STORE_REGISTERED"
    STORE_PROFILE_UPDATED = "STORE_PROFILE_UPDATED"
    PRODUCT_CREATED = "PRODUCT_CREATED"
    PRODUCT_UPDATED = "PRODUCT_UPDATED"
    PRODUCT_DEACTIVATED = "PRODUCT_DEACTIVATED"
    CATEGORY_CREATED = "CATEGORY_CREATED"
    CATEGORY_UPDATED = "CATEGORY_UPDATED"
    CATEGORY_DEACTIVATED = "CATEGORY_DEACTIVATED"
    DISCOUNT_CREATED = "DISCOUNT_CREATED"
    DISCOUNT_UPDATED = "DISCOUNT_UPDATED"
    DISCOUNT_STEP_ADVANCED = "DISCOUNT_STEP_ADVANCED"
    STORE_STATUS_CHANGED = "STORE_STATUS_CHANGED"
    USER_PERMISSION_CHANGED = "USER_PERMISSION_CHANGED"
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_STATUS_CHANGED = "ORDER_STATUS_CHANGED"
    ORDER_IDEMPOTENT_REPLAY = "ORDER_IDEMPOTENT_REPLAY"
    DELIVERY_SETTINGS_UPDATED = "DELIVERY_SETTINGS_UPDATED"
    CHAT_SESSION_STARTED = "CHAT_SESSION_STARTED"
    CHAT_SESSION_ENDED = "CHAT_SESSION_ENDED"
    AI_MESSAGE_HANDLED = "AI_MESSAGE_HANDLED"
    SUBSCRIPTION_CHANGED = "SUBSCRIPTION_CHANGED"
    WHATSAPP_HANDOFF = "WHATSAPP_HANDOFF"
    AI_RATE_LIMITED = "AI_RATE_LIMITED"
    SUPPLIER_CREATED = "SUPPLIER_CREATED"
    SUPPLIER_UPDATED = "SUPPLIER_UPDATED"
    SUPPLIER_DEACTIVATED = "SUPPLIER_DEACTIVATED"
    PURCHASE_ORDER_CREATED = "PURCHASE_ORDER_CREATED"
    PURCHASE_ORDER_SENT = "PURCHASE_ORDER_SENT"
    PURCHASE_ORDER_RECEIVED = "PURCHASE_ORDER_RECEIVED"
    PURCHASE_ORDER_CANCELLED = "PURCHASE_ORDER_CANCELLED"
    PURCHASE_ORDER_PAYMENT_RECORDED = "PURCHASE_ORDER_PAYMENT_RECORDED"
    STOCK_ADJUSTED = "STOCK_ADJUSTED"
    OWNER_CHAT_SESSION_STARTED = "OWNER_CHAT_SESSION_STARTED"
    OWNER_CHAT_SESSION_ENDED = "OWNER_CHAT_SESSION_ENDED"
    OWNER_AI_MESSAGE_HANDLED = "OWNER_AI_MESSAGE_HANDLED"
    CAMPAIGN_CREATED = "CAMPAIGN_CREATED"
    CAMPAIGN_UPDATED = "CAMPAIGN_UPDATED"
    CAMPAIGN_CANCELLED = "CAMPAIGN_CANCELLED"
    CAMPAIGN_CREATIVE_REGENERATED = "CAMPAIGN_CREATIVE_REGENERATED"
    POS_ORDER_CREATED = "POS_ORDER_CREATED"
    POS_ORDER_COMPLETED = "POS_ORDER_COMPLETED"
    POS_ORDER_VOIDED = "POS_ORDER_VOIDED"
    POS_SHIFT_OPENED = "POS_SHIFT_OPENED"
    POS_SHIFT_CLOSED = "POS_SHIFT_CLOSED"
    ORDER_DISPATCH_CREATED = "ORDER_DISPATCH_CREATED"
    ORDER_DISPATCH_CLAIMED = "ORDER_DISPATCH_CLAIMED"
    ORDER_DISPATCH_STATUS_CHANGED = "ORDER_DISPATCH_STATUS_CHANGED"
    CONNECTOR_SETTINGS_UPDATED = "CONNECTOR_SETTINGS_UPDATED"
    EMPLOYEE_SALARY_SET = "EMPLOYEE_SALARY_SET"
    EMPLOYEE_OVERTIME_RECORDED = "EMPLOYEE_OVERTIME_RECORDED"
    EXPENSE_CREATED = "EXPENSE_CREATED"
    EXPENSE_UPDATED = "EXPENSE_UPDATED"
    EXPENSE_DELETED = "EXPENSE_DELETED"
    PRODUCT_PRICE_CHANGED = "PRODUCT_PRICE_CHANGED"
    CAMPAIGN_PERFORMANCE_RECORDED = "CAMPAIGN_PERFORMANCE_RECORDED"


class StockFilter(StrEnum):
    """Which stock-status report to run (Enhance.txt item 5): the three tiles
    on the inventory dashboard, each backed by its own SQL filter rather than
    the client filtering a full product list."""

    IN_STOCK = "IN_STOCK"
    LOW_STOCK = "LOW_STOCK"
    OUT_OF_STOCK = "OUT_OF_STOCK"


class ConnectorPlatform(StrEnum):
    """A social/messaging channel a store can switch on (Enhance.txt item 7).
    Each toggle is a boolean column on `store_connectors`; this enum is the
    single source of truth for which platforms exist."""

    WHATSAPP = "WHATSAPP"
    FACEBOOK = "FACEBOOK"
    INSTAGRAM = "INSTAGRAM"
    X = "X"
    TIKTOK = "TIKTOK"
    YOUTUBE = "YOUTUBE"


class SalaryBasis(StrEnum):
    """How a store owner entered an employee's pay (Enhance.txt item 8). The
    row always stores all three normalised rates; this records which one the
    owner actually typed, for display ("edit the number you set")."""

    MONTHLY = "MONTHLY"
    DAILY = "DAILY"
    HOURLY = "HOURLY"


class ExpenseStatus(StrEnum):
    """Lifecycle of a manually-entered business expense (SQL reporting round).

    PENDING  — entered, not yet reviewed.
    APPROVED — counted in Profit & Loss and the Expenses report.
    REJECTED — kept for the record but excluded from P&L totals.
    """

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReportExportFormat(StrEnum):
    """Enhance.txt item 6: every report export route accepts a format choice
    instead of being hard-wired to CSV."""

    CSV = "CSV"
    XLSX = "XLSX"
    PDF = "PDF"


class LLMModelRole(StrEnum):
    """Section 43: cheap model for cheap work."""

    FAST = "fast"
    REASONING = "reasoning"
