"""Repository registry (Section 4 / 22).

Repositories are the only layer permitted to construct SQLAlchemy queries.
Tenant-owned repositories subclass `TenantRepository`, which forces an explicit
`store_id` on every accessor (Section 3).
"""

from app.repositories.audit_repository import AuditRepository
from app.repositories.base import BaseRepository, TenantRepository
from app.repositories.chat_repository import (
    ChatMessageRepository,
    ChatSessionRepository,
)
from app.repositories.customer_repository import CustomerRepository
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.discount_repository import (
    DiscountRepository,
    SessionDiscountStepRepository,
)
from app.repositories.location_repository import LocationRepository
from app.repositories.order_repository import OrderItemRepository, OrderRepository
from app.repositories.product_repository import (
    ProductImageRepository,
    ProductRepository,
)
from app.repositories.store_repository import StoreRepository, StoreUserRepository
from app.repositories.subscription_repository import (
    SubscriptionPlanRepository,
    SubscriptionRepository,
)
from app.repositories.user_repository import UserRepository

__all__ = [
    "AuditRepository",
    "BaseRepository",
    "ChatMessageRepository",
    "ChatSessionRepository",
    "CustomerRepository",
    "DeliveryRepository",
    "DiscountRepository",
    "LocationRepository",
    "OrderItemRepository",
    "OrderRepository",
    "ProductImageRepository",
    "ProductRepository",
    "SessionDiscountStepRepository",
    "StoreRepository",
    "StoreUserRepository",
    "SubscriptionPlanRepository",
    "SubscriptionRepository",
    "TenantRepository",
    "UserRepository",
]
