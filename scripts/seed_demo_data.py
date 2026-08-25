"""Seed idempotent demo data for manual testing.

Creates 5 demo stores, each with 5 suppliers, 6 products, 5 purchase orders
across the full PO lifecycle, and 5 customer orders across the order state
machine. Every entity is created through the real service layer (AuthService,
SupplierService, ProductService, PurchaseOrderService, OrderService), never by
raw SQL insert, so seeded rows obey exactly the same business rules as data
created through the API: server-side pricing, atomic stock decrement, PO number
allocation, audit logging.

SAFE TO RE-RUN
--------------
Every run first deletes the data a previous run created, then recreates it.
Cleanup is scoped by two markers and nothing else:

  * store owner / customer emails ending in ``@mrsales.demo``
  * store names beginning with ``[DEMO] ``

Rows that do not carry a demo marker are never read for deletion and never
touched. Your own real account, your own real store, and their orders,
suppliers and purchase orders are left completely alone.

DEMO CREDENTIALS (all demo accounts share one password)
-------------------------------------------------------
  Store owners : demo-store-1@mrsales.demo ... demo-store-5@mrsales.demo
  Customers    : demo-customer-1@mrsales.demo ... demo-customer-5@mrsales.demo
  Password     : DemoPass123!

Store owners sign in at POST /api/v1/auth/store/login, customers at
POST /api/v1/auth/customer/login. These are two separate token families; a
customer token is rejected on store routes and vice versa.

USAGE
-----
    ./.venv/Scripts/python.exe scripts/seed_demo_data.py

Runs against DATABASE_URL from .env. Point that at your dev database, never at
production.
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

# Allow `python scripts/seed_demo_data.py` from the repo root without installing
# the package: the app lives one directory up from this file.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.enums import AuthContextType, OrderStatus, Role  # noqa: E402
from app.core.permissions import permissions_for  # noqa: E402
from app.core.security import AuthContext  # noqa: E402
from app.models.customer import Customer  # noqa: E402
from app.models.order import Order  # noqa: E402
from app.models.purchase_order import PurchaseOrder  # noqa: E402
from app.models.store import Store  # noqa: E402
from app.models.store_user import StoreUser  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.auth import CustomerRegisterRequest, StoreRegisterRequest  # noqa: E402
from app.schemas.order import OrderCreateRequest  # noqa: E402
from app.schemas.pricing import CartLineInput  # noqa: E402
from app.schemas.product import ProductCreateRequest  # noqa: E402
from app.schemas.purchase_order import (  # noqa: E402
    PurchaseOrderCreateRequest,
    PurchaseOrderLineInput,
    PurchaseOrderReceiveLineInput,
    PurchaseOrderReceiveRequest,
)
from app.schemas.supplier import (  # noqa: E402
    ProductSupplierLinkRequest,
    SupplierCreateRequest,
)
from app.services.auth_service import AuthService  # noqa: E402
from app.services.order_service import OrderService  # noqa: E402
from app.services.product_service import ProductService  # noqa: E402
from app.services.purchase_order_service import PurchaseOrderService  # noqa: E402
from app.services.supplier_service import SupplierService  # noqa: E402

# --- markers: the ONLY things this script will ever delete -------------------

DEMO_EMAIL_DOMAIN = "mrsales.demo"
DEMO_STORE_PREFIX = "[DEMO] "
DEMO_PASSWORD = "DemoPass123!"

STORE_COUNT = 5
SUPPLIERS_PER_STORE = 5
PURCHASE_ORDERS_PER_STORE = 5
ORDERS_PER_STORE = 5


@dataclass
class Counters:
    """Tally of what this run created, for the closing summary."""

    stores: int = 0
    store_owners: int = 0
    customers: int = 0
    suppliers: int = 0
    products: int = 0
    product_supplier_links: int = 0
    purchase_orders: int = 0
    purchase_order_payments: int = 0
    orders: int = 0
    deleted_stores: int = 0
    deleted_users: int = 0
    po_status_breakdown: dict[str, int] = field(default_factory=dict)
    order_status_breakdown: dict[str, int] = field(default_factory=dict)

    def note_po(self, status: str) -> None:
        self.po_status_breakdown[status] = self.po_status_breakdown.get(status, 0) + 1

    def note_order(self, status: str) -> None:
        self.order_status_breakdown[status] = (
            self.order_status_breakdown.get(status, 0) + 1
        )


# --- per-store demo catalogue ------------------------------------------------

STORE_BLUEPRINTS: list[dict] = [
    {
        "slug": "green-grocer",
        "name": "Green Grocer",
        "owner": "Hana Farouk",
        "description": "Fresh produce, dairy and pantry staples.",
        "suppliers": [
            ("Nile Delta Farms", "Sayed Abdel Rahman", 30),
            ("Cairo Dairy Co.", "Mona Salah", 14),
            ("Red Sea Foods", "Karim Naguib", 45),
            ("Oasis Organics", "Laila Hassan", 30),
            ("Upper Egypt Grains", "Tarek Fouad", 60),
        ],
        "products": [
            ("Tomatoes, 1kg", "45.00", "18.00", "kg"),
            ("Fresh Milk, 1L", "38.50", "22.00", "bottle"),
            ("White Rice, 5kg", "180.00", "120.00", "bag"),
            ("Olive Oil, 1L", "260.00", "175.00", "bottle"),
            ("Free-range Eggs, 30", "165.00", "110.00", "tray"),
            ("Feta Cheese, 500g", "95.00", "62.00", "pack"),
        ],
    },
    {
        "slug": "cairo-electronics",
        "name": "Cairo Electronics",
        "owner": "Omar Zaki",
        "description": "Phones, laptops and accessories.",
        "suppliers": [
            ("TechBridge Import", "Amir Lotfy", 45),
            ("Gulf Distribution", "Yousef Rahman", 30),
            ("Smart Parts Egypt", "Dina Adel", 21),
            ("Delta Accessories", "Sherif Kamal", 30),
            ("PowerCell Trading", "Nour El Din", 60),
        ],
        "products": [
            ("USB-C Cable 2m", "120.00", "58.00", "piece"),
            ("Wireless Mouse", "450.00", "260.00", "piece"),
            ("Bluetooth Earbuds", "1250.00", "780.00", "piece"),
            ("Laptop Stand", "680.00", "390.00", "piece"),
            ("Power Bank 20000mAh", "1450.00", "920.00", "piece"),
            ("Phone Case", "180.00", "72.00", "piece"),
        ],
    },
    {
        "slug": "bella-pharmacy",
        "name": "Bella Pharmacy",
        "owner": "Nadia Ibrahim",
        "description": "Everyday medicines, vitamins and personal care.",
        "suppliers": [
            ("MedSupply Egypt", "Hossam Barakat", 30),
            ("PharmaLink", "Rania Gaber", 45),
            ("VitaCare Distribution", "Ahmed Sobhy", 30),
            ("HealthFirst Wholesale", "Salma Nabil", 21),
            ("Global Medic Trading", "Waleed Anis", 60),
        ],
        "products": [
            ("Vitamin C 1000mg, 30 tabs", "150.00", "88.00", "box"),
            ("Hand Sanitizer 500ml", "85.00", "44.00", "bottle"),
            ("Paracetamol 500mg, 20", "35.00", "17.00", "strip"),
            ("Sunscreen SPF50", "320.00", "195.00", "tube"),
            ("Baby Wipes, 72", "110.00", "63.00", "pack"),
            ("Digital Thermometer", "290.00", "165.00", "piece"),
        ],
    },
    {
        "slug": "urban-threads",
        "name": "Urban Threads",
        "owner": "Youssef Adel",
        "description": "Casual clothing and footwear.",
        "suppliers": [
            ("Alexandria Textiles", "Mahmoud Selim", 45),
            ("Denim House", "Iman Rashad", 30),
            ("Footwear Direct", "Bassem Farid", 60),
            ("Knit & Weave Co.", "Heba Mostafa", 30),
            ("Accessory Lane", "Ziad Hamdy", 21),
        ],
        "products": [
            ("Cotton T-Shirt", "320.00", "165.00", "piece"),
            ("Slim Jeans", "890.00", "480.00", "piece"),
            ("Canvas Sneakers", "1100.00", "620.00", "pair"),
            ("Hooded Sweatshirt", "750.00", "410.00", "piece"),
            ("Leather Belt", "380.00", "190.00", "piece"),
            ("Cotton Socks, 3 pairs", "150.00", "68.00", "pack"),
        ],
    },
    {
        "slug": "home-and-hearth",
        "name": "Home & Hearth",
        "owner": "Mariam Shafik",
        "description": "Kitchenware, bedding and small home goods.",
        "suppliers": [
            ("Ceramica Masr", "Fady Wagih", 30),
            ("Linen Works", "Sara Elhawary", 45),
            ("KitchenPro Supply", "Hatem Refaat", 30),
            ("Glassware Traders", "Nihal Samir", 21),
            ("Comfort Bedding Co.", "Ehab Younis", 60),
        ],
        "products": [
            ("Ceramic Mug", "95.00", "42.00", "piece"),
            ("Cotton Bed Sheet Set", "1450.00", "820.00", "set"),
            ("Non-stick Frying Pan", "780.00", "440.00", "piece"),
            ("Drinking Glasses, 6", "260.00", "135.00", "set"),
            ("Bath Towel", "310.00", "168.00", "piece"),
            ("Storage Basket", "220.00", "115.00", "piece"),
        ],
    },
]


# --- helpers -----------------------------------------------------------------


def store_email(index: int) -> str:
    return f"demo-store-{index}@{DEMO_EMAIL_DOMAIN}"


def customer_email(index: int) -> str:
    return f"demo-customer-{index}@{DEMO_EMAIL_DOMAIN}"


def store_auth_for(user: User, store: Store, membership: StoreUser) -> AuthContext:
    """The same AuthContext a real store-owner JWT would produce."""
    return AuthContext(
        user_id=user.id,
        context_type=AuthContextType.STORE_USER,
        role=membership.role,
        token_id=f"seed-{uuid.uuid4().hex[:8]}",
        store_id=store.id,
        store_user_id=membership.id,
        is_verified=True,
        permissions=permissions_for(membership.role),
    )


def customer_auth_for(user: User, customer: Customer) -> AuthContext:
    """The same AuthContext a real customer JWT would produce."""
    return AuthContext(
        user_id=user.id,
        context_type=AuthContextType.CUSTOMER,
        role=Role.CUSTOMER,
        token_id=f"seed-{uuid.uuid4().hex[:8]}",
        customer_id=customer.id,
        is_verified=True,
        permissions=frozenset(),
    )


# --- cleanup -----------------------------------------------------------------


async def cleanup_previous_run(session: AsyncSession, counters: Counters) -> None:
    """Delete only what a previous run of this script created.

    Selection is by demo marker (email domain / store-name prefix) and nothing
    else, so a row belonging to the real owner can never be selected here.
    Deletion order matters, because two foreign keys are deliberately RESTRICT
    rather than CASCADE (a supplier or product with purchasing history must not
    silently vanish):

      1. orders            — reference both a customer and a store
      2. purchase_orders   — cascades to its items and payments, which is what
                             releases the RESTRICT holds that
                             purchase_order_items has on products and that
                             purchase_orders has on suppliers
      3. stores            — now free to cascade to products, suppliers,
                             stock movements and the rest of the store tree
      4. customers         — RESTRICT onto users, so they precede it
      5. users             — store_users cascades from here
    """
    demo_user_ids = (
        await session.execute(
            select(User.id).where(User.email.like(f"%@{DEMO_EMAIL_DOMAIN}"))
        )
    ).scalars().all()

    demo_store_ids = (
        await session.execute(
            select(Store.id).where(Store.name.like(f"{DEMO_STORE_PREFIX}%"))
        )
    ).scalars().all()

    if not demo_user_ids and not demo_store_ids:
        print("  nothing from a previous run to clean up")
        return

    # Orders reference both a customer and a store; remove them first so neither
    # cascade order can trip a RESTRICT foreign key.
    if demo_store_ids:
        await session.execute(delete(Order).where(Order.store_id.in_(demo_store_ids)))
    if demo_user_ids:
        demo_customer_ids = (
            await session.execute(
                select(Customer.id).where(Customer.user_id.in_(demo_user_ids))
            )
        ).scalars().all()
        if demo_customer_ids:
            await session.execute(
                delete(Order).where(Order.customer_id.in_(demo_customer_ids))
            )

    # Purchase orders hold RESTRICT references onto products (via
    # purchase_order_items) and onto suppliers. Removing them first lets the
    # store cascade below run cleanly.
    if demo_store_ids:
        await session.execute(
            delete(PurchaseOrder).where(PurchaseOrder.store_id.in_(demo_store_ids))
        )

    if demo_store_ids:
        await session.execute(delete(Store).where(Store.id.in_(demo_store_ids)))
        counters.deleted_stores = len(demo_store_ids)
    if demo_user_ids:
        # customers.user_id is RESTRICT too (a person's purchase history must
        # not disappear by deleting the login), so the customer rows go before
        # their users. store_users cascades on its own.
        await session.execute(
            delete(Customer).where(Customer.user_id.in_(demo_user_ids))
        )
        await session.execute(delete(User).where(User.id.in_(demo_user_ids)))
        counters.deleted_users = len(demo_user_ids)

    await session.commit()
    print(
        f"  removed {counters.deleted_stores} demo store(s) "
        f"and {counters.deleted_users} demo account(s) from a previous run"
    )


# --- seeding -----------------------------------------------------------------


async def seed_store(
    session: AsyncSession,
    index: int,
    blueprint: dict,
    counters: Counters,
) -> tuple[Store, list]:
    """Create one demo store with its suppliers, products and purchase orders."""
    auth_service = AuthService(session)
    result = await auth_service.register_store_owner(
        StoreRegisterRequest(
            email=store_email(index),
            password=DEMO_PASSWORD,
            store_name=f"{DEMO_STORE_PREFIX}{blueprint['name']}",
            owner_name=blueprint["owner"],
            description=blueprint["description"],
            store_phone=f"+2010000{index:04d}",
            whatsapp_number=f"+2010000{index:04d}",
        )
    )
    counters.stores += 1
    counters.store_owners += 1

    store = await session.get(Store, result.identity.store_id)
    user = await session.get(User, result.identity.user_id)
    membership = await session.get(StoreUser, result.identity.store_user_id)
    assert store is not None and user is not None and membership is not None
    auth = store_auth_for(user, store, membership)

    # --- suppliers ---
    supplier_service = SupplierService(session)
    suppliers = []
    for name, contact, terms in blueprint["suppliers"]:
        supplier = await supplier_service.create(
            auth,
            SupplierCreateRequest(
                name=name,
                contact_person=contact,
                phone=f"+2011{uuid.uuid4().int % 100000000:08d}",
                email=f"{name.lower().replace(' ', '').replace('.', '').replace('&', 'and')}@example.com",
                address="Industrial Zone, Cairo, Egypt",
                payment_terms_days=terms,
                notes=f"Net {terms} payment terms.",
            ),
        )
        suppliers.append(supplier)
        counters.suppliers += 1

    # --- products, each linked to a supplier at a cost price ---
    product_service = ProductService(session)
    products = []
    for position, (name, price, cost, unit) in enumerate(blueprint["products"]):
        product = await product_service.create(
            auth,
            ProductCreateRequest(
                name=name,
                description=f"{name} sold by {blueprint['name']}.",
                sku=f"{blueprint['slug'][:4].upper()}-{position + 1:03d}",
                price=Decimal(price),
                currency="EGP",
                unit_quantity=Decimal("1"),
                unit_name=unit,
                low_stock_threshold=Decimal("10"),
                reorder_point=Decimal("20"),
                track_inventory=True,
            ),
        )
        products.append(product)
        counters.products += 1

        # Rotate suppliers so spend-by-supplier reporting has variety, and give
        # every product a primary supplier so a PO can price it without an
        # explicit unit_cost override.
        await supplier_service.link_product(
            auth,
            suppliers[position % len(suppliers)].id,
            ProductSupplierLinkRequest(
                product_id=product.id,
                cost_price=Decimal(cost),
                is_primary=True,
            ),
        )
        counters.product_supplier_links += 1

    await seed_purchase_orders(session, auth, suppliers, products, counters)
    return store, products


async def seed_purchase_orders(
    session: AsyncSession,
    auth: AuthContext,
    suppliers: Sequence,
    products: Sequence,
    counters: Counters,
) -> None:
    """Five POs per store, one in each lifecycle state.

    DRAFT, SENT, PARTIALLY_RECEIVED, RECEIVED (with a payment recorded), and
    CANCELLED. The received ones are what put real stock on the shelf for the
    customer orders that follow.
    """
    service = PurchaseOrderService(session)
    today = date.today()

    async def create(supplier_index: int, product_slice: slice, quantity: str):
        chosen = list(products)[product_slice]
        payload = PurchaseOrderCreateRequest(
            supplier_id=suppliers[supplier_index].id,
            items=[
                PurchaseOrderLineInput(
                    product_id=product.id,
                    quantity=Decimal(quantity),
                    # Cost comes from the product_suppliers link where one
                    # exists; an explicit override keeps the PO valid for the
                    # products linked to a different supplier.
                    unit_cost=Decimal("50.00"),
                )
                for product in chosen
            ],
            due_date=today + timedelta(days=30),
            expected_delivery_date=today + timedelta(days=7),
            notes="Seeded demo purchase order.",
        )
        return await service.create_draft(auth, payload)

    # 1. DRAFT — created and left alone.
    await create(0, slice(0, 2), "40")
    counters.purchase_orders += 1
    counters.note_po("DRAFT")

    # 2. SENT — awaiting delivery.
    sent = await create(1, slice(2, 4), "60")
    await service.send(auth, sent.id)
    counters.purchase_orders += 1
    counters.note_po("SENT")

    # 3. PARTIALLY_RECEIVED — half of each line delivered.
    partial = await create(2, slice(0, 3), "100")
    partial = await service.send(auth, partial.id)
    await service.receive(
        auth,
        partial.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=item.id, quantity_received_now=Decimal("40")
                )
                for item in partial.items
            ]
        ),
    )
    counters.purchase_orders += 1
    counters.note_po("PARTIALLY_RECEIVED")

    # 4. RECEIVED in full, then paid in full — this is the stock the demo
    #    customer orders sell against.
    received = await create(3, slice(0, 6), "200")
    received = await service.send(auth, received.id)
    received = await service.receive(
        auth,
        received.id,
        PurchaseOrderReceiveRequest(
            lines=[
                PurchaseOrderReceiveLineInput(
                    item_id=item.id,
                    quantity_received_now=Decimal(item.quantity_ordered),
                )
                for item in received.items
            ]
        ),
    )
    await service.record_payment(
        auth,
        received.id,
        Decimal(received.total_cost),
        method="bank transfer",
        notes="Seeded demo payment, paid in full.",
    )
    counters.purchase_orders += 1
    counters.purchase_order_payments += 1
    counters.note_po("RECEIVED (paid in full)")

    # 5. CANCELLED — drafted then cancelled before anything shipped.
    cancelled = await create(4, slice(4, 6), "25")
    await service.cancel(auth, cancelled.id)
    counters.purchase_orders += 1
    counters.note_po("CANCELLED")


async def seed_customer_and_orders(
    session: AsyncSession,
    index: int,
    store: Store,
    products: Sequence,
    counters: Counters,
) -> None:
    """One demo customer per store, placing 5 real orders against real stock.

    Orders go through OrderService, so each one prices server-side and
    decrements stock exactly as a real purchase would. Statuses are then walked
    along the real state machine — no status is written directly.
    """
    auth_service = AuthService(session)
    result = await auth_service.register_customer(
        CustomerRegisterRequest(
            email=customer_email(index),
            password=DEMO_PASSWORD,
            first_name="Demo",
            last_name=f"Customer {index}",
            phone=f"+2012000{index:04d}",
            address=f"{index} Demo Street, Cairo, Egypt",
        )
    )
    counters.customers += 1

    user = await session.get(User, result.identity.user_id)
    customer = await session.get(Customer, result.identity.customer_id)
    assert user is not None and customer is not None
    customer_auth = customer_auth_for(user, customer)

    order_service = OrderService(session)
    store_owner_user = await session.get(User, store.owner_user_id)
    membership = (
        await session.execute(
            select(StoreUser).where(StoreUser.store_id == store.id)
        )
    ).scalars().first()
    assert store_owner_user is not None and membership is not None
    owner_auth = store_auth_for(store_owner_user, store, membership)

    # Each order buys a different pair of products so stock movements vary.
    plans: list[tuple[list[int], list[OrderStatus]]] = [
        ([0, 1], []),  # stays PENDING
        ([1, 2], [OrderStatus.CONFIRMED]),
        ([2, 3], [OrderStatus.CONFIRMED, OrderStatus.PROCESSING]),
        (
            [3, 4],
            [
                OrderStatus.CONFIRMED,
                OrderStatus.PROCESSING,
                OrderStatus.OUT_FOR_DELIVERY,
                OrderStatus.DELIVERED,
            ],
        ),
        ([4, 5], [OrderStatus.CANCELLED]),  # restocks, per the cancellation rule
    ]

    for position, (product_indexes, transitions) in enumerate(plans):
        order = await order_service.create_order(
            customer_auth,
            OrderCreateRequest(
                store_id=store.id,
                items=[
                    CartLineInput(product_id=products[i].id, quantity=2)
                    for i in product_indexes
                ],
                delivery_requested=False,
                shipping_address=f"{index} Demo Street, Cairo, Egypt",
                idempotency_key=f"demo-{store.id}-{position + 1}",
            ),
        )
        counters.orders += 1

        for new_status in transitions:
            order = await order_service.update_status_as_store(
                owner_auth, order.id, new_status
            )

        counters.note_order(
            transitions[-1].value if transitions else OrderStatus.PENDING.value
        )


# --- entry point -------------------------------------------------------------


def print_summary(counters: Counters) -> None:
    line = "=" * 68
    print(f"\n{line}\nDEMO SEED COMPLETE\n{line}")
    if counters.deleted_stores or counters.deleted_users:
        print(
            f"Cleaned up first : {counters.deleted_stores} store(s), "
            f"{counters.deleted_users} account(s) from the previous run"
        )
    print("\nCreated:")
    print(f"  Stores                 : {counters.stores}")
    print(f"  Store owner accounts   : {counters.store_owners}")
    print(f"  Customer accounts      : {counters.customers}")
    print(f"  Suppliers              : {counters.suppliers}")
    print(f"  Products               : {counters.products}")
    print(f"  Product-supplier links : {counters.product_supplier_links}")
    print(f"  Purchase orders        : {counters.purchase_orders}")
    print(f"  PO payments recorded   : {counters.purchase_order_payments}")
    print(f"  Customer orders        : {counters.orders}")

    print("\n  Purchase orders by status:")
    for status, count in sorted(counters.po_status_breakdown.items()):
        print(f"    {status:<26} {count}")
    print("\n  Customer orders by status:")
    for status, count in sorted(counters.order_status_breakdown.items()):
        print(f"    {status:<26} {count}")

    print(f"\n{line}\nLOG IN AND TRY IT\n{line}")
    print("Store owner (store dashboard, suppliers, purchase orders, reports):")
    print("  POST /api/v1/auth/store/login")
    print(f"    email    : {store_email(1)}")
    print(f"    password : {DEMO_PASSWORD}")
    print("\nCustomer (browse, chat, place an order):")
    print("  POST /api/v1/auth/customer/login")
    print(f"    email    : {customer_email(1)}")
    print(f"    password : {DEMO_PASSWORD}")
    print(
        f"\nStores 2-5 follow the same pattern: demo-store-N@{DEMO_EMAIL_DOMAIN} "
        f"and demo-customer-N@{DEMO_EMAIL_DOMAIN}, N = 1..{STORE_COUNT}."
    )
    print(
        "\nRe-running this script deletes and recreates ONLY the accounts above "
        f"(emails @{DEMO_EMAIL_DOMAIN}) and stores named '{DEMO_STORE_PREFIX}...'."
        "\nYour own real account and its data are never touched."
    )
    print(line)


async def main() -> None:
    engine = create_async_engine(settings.database_url, poolclass=None)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    counters = Counters()

    print(f"Seeding demo data into: {settings.database_url.rsplit('@', 1)[-1]}")
    print("\nCleaning up any previous demo run...")
    try:
        async with factory() as session:
            await cleanup_previous_run(session, counters)

        print(f"\nCreating {STORE_COUNT} demo stores...")
        for index, blueprint in enumerate(STORE_BLUEPRINTS[:STORE_COUNT], start=1):
            async with factory() as session:
                store, products = await seed_store(session, index, blueprint, counters)
                await seed_customer_and_orders(
                    session, index, store, products, counters
                )
            print(
                f"  [{index}/{STORE_COUNT}] {DEMO_STORE_PREFIX}{blueprint['name']} "
                f"- {SUPPLIERS_PER_STORE} suppliers, {len(products)} products, "
                f"{PURCHASE_ORDERS_PER_STORE} POs, {ORDERS_PER_STORE} orders"
            )
    finally:
        await engine.dispose()

    print_summary(counters)


if __name__ == "__main__":
    asyncio.run(main())
