"""v1 router aggregation (Section 19). One place that knows every route module."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin_routes,
    auth_routes,
    batch_routes,
    business_report_routes,
    campaign_routes,
    category_routes,
    chat_routes,
    combo_routes,
    connector_routes,
    customer_routes,
    delivery_routes,
    discount_routes,
    hr_routes,
    inventory_routes,
    item_routes,
    location_routes,
    order_dispatch_routes,
    order_routes,
    owner_chat_routes,
    pos_order_routes,
    pos_shift_routes,
    pricing_routes,
    product_routes,
    purchase_order_routes,
    report_routes,
    store_routes,
    subscription_routes,
    supplier_routes,
    telegram_webhook_routes,
    whatsapp_webhook_routes,
)

api_router = APIRouter()
api_router.include_router(admin_routes.router)
api_router.include_router(auth_routes.router)
api_router.include_router(batch_routes.router)
api_router.include_router(business_report_routes.router)
api_router.include_router(business_report_routes.expense_router)
api_router.include_router(business_report_routes.campaign_performance_router)
api_router.include_router(campaign_routes.router)
api_router.include_router(category_routes.router)
api_router.include_router(chat_routes.router)
api_router.include_router(combo_routes.router)
api_router.include_router(connector_routes.router)
api_router.include_router(customer_routes.router)
api_router.include_router(delivery_routes.router)
api_router.include_router(discount_routes.router)
api_router.include_router(hr_routes.router)
api_router.include_router(inventory_routes.router)
api_router.include_router(item_routes.router)
api_router.include_router(location_routes.router)
api_router.include_router(order_dispatch_routes.router)
api_router.include_router(order_routes.router)
api_router.include_router(owner_chat_routes.router)
api_router.include_router(pos_order_routes.router)
api_router.include_router(pos_shift_routes.router)
api_router.include_router(pricing_routes.router)
api_router.include_router(product_routes.router)
api_router.include_router(product_routes.media_router)
api_router.include_router(purchase_order_routes.router)
api_router.include_router(report_routes.router)
api_router.include_router(store_routes.router)
api_router.include_router(subscription_routes.router)
api_router.include_router(supplier_routes.router)
api_router.include_router(telegram_webhook_routes.router)
api_router.include_router(whatsapp_webhook_routes.router)
