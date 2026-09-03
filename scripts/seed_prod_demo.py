"""Minimal demo seed for the live/production database.

Creates exactly:

  * 2 customer accounts
  * 1 FREE store  (no subscription) with 5 products
  * 1 PAID store  (live "pro" subscription -> StoreTier.PAID) with 5 products
  * an opening stock of 100 units on every product, via InventoryService

Every row is created through the real service layer (AuthService,
ProductService, InventoryService, SubscriptionService), so it obeys the same
business rules as data created through the API.

SAFE TO RE-RUN
--------------
Teardown is delegated to ``seed_demo_data.cleanup_previous_run`` and is scoped
by two markers and nothing else:

  * accounts whose email ends in ``@mrsales.demo``
  * stores whose name begins with ``[DEMO] ``

Any real store or account you create later is never touched.

USAGE (run INSIDE the api container -- DATABASE_URL resolves to the compose
``db`` host, not localhost)
--------------------------------------------------------------------------
    docker cp scripts/seed_prod_demo.py mrsales-api-1:/srv/scripts/
    docker exec mrsales-api-1 python scripts/seed_prod_demo.py
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.models.store import Store  # noqa: E402
from app.models.store_user import StoreUser  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.auth import CustomerRegisterRequest, StoreRegisterRequest  # noqa: E402
from app.schemas.product import ProductCreateRequest  # noqa: E402
from app.services.auth_service import AuthService  # noqa: E402
from app.services.inventory_service import InventoryService  # noqa: E402
from app.services.product_service import ProductService  # noqa: E402
from app.services.subscription_service import SubscriptionService  # noqa: E402

# Reuse the tested, marker-scoped teardown from the full demo seeder.
from scripts.seed_demo_data import (  # noqa: E402
    DEMO_PASSWORD,
    DEMO_STORE_PREFIX,
    Counters,
    cleanup_previous_run,
    store_auth_for,
)

OPENING_STOCK = Decimal("100")
PAID_PLAN_CODE = "pro"

CUSTOMERS = [
    {
        "email": "demo-customer-1@mrsales.demo",
        "first_name": "Demo",
        "last_name": "Customer One",
        "phone": "+201200000001",
        "address": "1 Demo Street, Cairo, Egypt",
    },
    {
        "email": "demo-customer-2@mrsales.demo",
        "first_name": "Demo",
        "last_name": "Customer Two",
        "phone": "+201200000002",
        "address": "2 Demo Street, Cairo, Egypt",
    },
]

FREE_STORE = {
    "email": "demo-free-store@mrsales.demo",
    "name": "[DEMO] Nile Fresh Market",
    "owner": "Hana Farouk",
    "description": "Fresh produce, dairy and pantry staples. (Free tier demo store.)",
    "slug": "nilefresh",
    "products": [
        ("Tomatoes, 1kg", "45.00", "kg"),
        ("Fresh Milk, 1L", "38.50", "bottle"),
        ("White Rice, 5kg", "180.00", "bag"),
        ("Olive Oil, 1L", "260.00", "bottle"),
        ("Free-range Eggs, 30", "165.00", "tray"),
    ],
}

PAID_STORE = {
    "email": "demo-paid-store@mrsales.demo",
    "name": "[DEMO] Cairo Gadgets",
    "owner": "Omar Zaki",
    "description": "Phones, laptops and accessories. (Paid tier demo store.)",
    "slug": "cairogad",
    "products": [
        ("USB-C Cable 2m", "120.00", "piece"),
        ("Wireless Mouse", "450.00", "piece"),
        ("Bluetooth Earbuds", "1250.00", "piece"),
        ("Laptop Stand", "680.00", "piece"),
        ("Power Bank 20000mAh", "1450.00", "piece"),
    ],
}


async def seed_customer(session, spec: dict) -> None:
    result = await AuthService(session).register_customer(
        CustomerRegisterRequest(
            email=spec["email"],
            password=DEMO_PASSWORD,
            first_name=spec["first_name"],
            last_name=spec["last_name"],
            phone=spec["phone"],
            address=spec["address"],
        )
    )
    await session.commit()
    print(f"  customer  {spec['email']}  (id {result.identity.user_id})")


async def seed_store(session, spec: dict, *, paid: bool) -> None:
    auth_service = AuthService(session)
    result = await auth_service.register_store_owner(
        StoreRegisterRequest(
            email=spec["email"],
            password=DEMO_PASSWORD,
            store_name=spec["name"],
            owner_name=spec["owner"],
            description=spec["description"],
            store_phone="+201000000001",
            whatsapp_number="+201000000001",
        )
    )
    await session.commit()

    store = await session.get(Store, result.identity.store_id)
    user = await session.get(User, result.identity.user_id)
    membership = await session.get(StoreUser, result.identity.store_user_id)
    assert store is not None and user is not None and membership is not None
    auth = store_auth_for(user, store, membership)

    product_service = ProductService(session)
    inventory_service = InventoryService(session)
    for position, (name, price, unit) in enumerate(spec["products"], start=1):
        product = await product_service.create(
            auth,
            ProductCreateRequest(
                name=name,
                description=f"{name} sold by {spec['name'].removeprefix(DEMO_STORE_PREFIX)}.",
                sku=f"{spec['slug'][:4].upper()}-{position:03d}",
                price=Decimal(price),
                currency="EGP",
                unit_quantity=Decimal("1"),
                unit_name=unit,
                low_stock_threshold=Decimal("10"),
                reorder_point=Decimal("20"),
                track_inventory=True,
            ),
        )
        await session.commit()
        await inventory_service.manual_adjustment(
            auth,
            product.id,
            OPENING_STOCK,
            reason_note="Seeded opening stock for demo.",
        )

    tier = "FREE"
    if paid:
        sub = await SubscriptionService(session).subscribe(auth, PAID_PLAN_CODE)
        tier = f"PAID (plan '{PAID_PLAN_CODE}', subscription {sub.id}, status {sub.status.value})"

    print(
        f"  store     {spec['email']}  '{spec['name']}'  "
        f"{len(spec['products'])} products @ {OPENING_STOCK} stock  ->  {tier}"
    )


async def main() -> None:
    engine = create_async_engine(settings.database_url, poolclass=None)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    target = str(settings.database_url).rsplit("@", 1)[-1]
    print(f"Seeding minimal demo data into: {target}\n")

    try:
        print("Cleaning up any previous demo run (markers: @mrsales.demo / '[DEMO] ')...")
        async with factory() as session:
            await cleanup_previous_run(session, Counters())

        print("\nCreating customers...")
        for spec in CUSTOMERS:
            async with factory() as session:
                await seed_customer(session, spec)

        print("\nCreating stores...")
        async with factory() as session:
            await seed_store(session, FREE_STORE, paid=False)
        async with factory() as session:
            await seed_store(session, PAID_STORE, paid=True)
    finally:
        await engine.dispose()

    line = "=" * 68
    print(f"\n{line}\nDONE\n{line}")
    print("Customers  -> POST /api/v1/auth/customer/login")
    for spec in CUSTOMERS:
        print(f"    {spec['email']}   /   {DEMO_PASSWORD}")
    print("\nStores     -> POST /api/v1/auth/store/login")
    print(f"    {FREE_STORE['email']}   /   {DEMO_PASSWORD}   (FREE tier)")
    print(f"    {PAID_STORE['email']}   /   {DEMO_PASSWORD}   (PAID tier)")
    print(f"\nRe-running deletes & recreates ONLY @mrsales.demo accounts and")
    print(f"'{DEMO_STORE_PREFIX}...' stores. Real data is never touched.")
    print(line)


if __name__ == "__main__":
    asyncio.run(main())
