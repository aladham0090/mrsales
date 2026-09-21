"""Model registry.

Importing every model here is what makes `Base.metadata` complete for Alembic
autogeneration and for test-time table creation.
"""

from app.database.base import Base
from app.models.audit_log import AuditLog
from app.models.batch import Batch, BatchItem, BatchProduction
from app.models.campaign import Campaign, CampaignProduct
from app.models.campaign_performance import CampaignPerformance
from app.models.category import Category
from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.models.combo import Combo, ComboItem
from app.models.connector import StoreConnectorSettings
from app.models.customer import Customer
from app.models.delivery import StoreDeliverySettings
from app.models.discount import Discount, SessionDiscountStep
from app.models.expense import Expense
from app.models.item import Item
from app.models.item_stock_movement import ItemStockMovement
from app.models.location import StoreLocation
from app.models.order import Order
from app.models.order_dispatch import OrderDispatch
from app.models.order_item import OrderItem
from app.models.order_payment_verification import OrderPaymentVerification
from app.models.owner_chat import OwnerChatMessage, OwnerChatSession
from app.models.pos_order import PosOrder, PosOrderItem
from app.models.pos_shift import PosShift
from app.models.product import Product, ProductImage
from app.models.product_price_history import ProductPriceHistory
from app.models.store_cash_movement import StoreCashMovement
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderPayment,
)
from app.models.stock_movement import StockMovement
from app.models.store import Store
from app.models.store_user import StoreUser
from app.models.supplier import ProductSupplier, Supplier
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.user import User

__all__ = [
    "Base",
    "AuditLog",
    "Batch",
    "BatchItem",
    "BatchProduction",
    "Campaign",
    "CampaignPerformance",
    "CampaignProduct",
    "Category",
    "ChatMessage",
    "ChatSession",
    "Combo",
    "ComboItem",
    "Customer",
    "Discount",
    "Expense",
    "Item",
    "ItemStockMovement",
    "Order",
    "OrderDispatch",
    "OrderItem",
    "OrderPaymentVerification",
    "OwnerChatMessage",
    "OwnerChatSession",
    "PosOrder",
    "PosOrderItem",
    "PosShift",
    "Product",
    "ProductImage",
    "ProductPriceHistory",
    "ProductSupplier",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "PurchaseOrderPayment",
    "SessionDiscountStep",
    "StockMovement",
    "Store",
    "StoreCashMovement",
    "StoreConnectorSettings",
    "StoreDeliverySettings",
    "StoreLocation",
    "StoreUser",
    "Subscription",
    "SubscriptionPlan",
    "Supplier",
    "User",
]
