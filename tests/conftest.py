"""Shared test fixtures.

Integration and API tests run against a REAL Postgres database
(`TEST_DATABASE_URL`) — the DB constraints are part of what we are testing
(atomic discount increments, the idempotency unique index, check constraints),
so mocking the database would test nothing that matters.

Schema is created from `Base.metadata` once per session against the test
database; the Alembic migration is verified separately against the same DB.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.enums import AuthContextType, Role, StoreStatus
from app.core.permissions import permissions_for
from app.core.redis_client import reset_memory_fallback
from app.core.security import AuthContext, create_access_token, hash_password
from app.models import Base
from app.models.chat_session import ChatSession
from app.models.customer import Customer
from app.models.delivery import StoreDeliverySettings
from app.models.product import Product
from app.models.store import Store
from app.models.store_user import StoreUser
from app.models.subscription import SubscriptionPlan
from app.models.user import User

TEST_PASSWORD = "TestPassw0rd"


@pytest_asyncio.fixture(scope="session")
async def engine():
    test_engine = create_async_engine(settings.test_database_url, poolclass=None)
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest_asyncio.fixture
async def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


@pytest_asyncio.fixture(autouse=True)
async def clean_database(engine) -> AsyncGenerator[None, None]:
    """Empty every table between tests.

    `DELETE` rather than `TRUNCATE`: truncate takes ACCESS EXCLUSIVE and
    recreates relation files, which costs ~6s per call on Docker Desktop's
    filesystem. Deleting in reverse dependency order is ~0.01s and keeps every
    FK/CHECK constraint in play, which is the point of using a real database.
    """
    reset_memory_fallback()
    await _flush_redis()
    yield
    from sqlalchemy import text

    async with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            await connection.execute(text(f'DELETE FROM "{table.name}"'))


async def _flush_redis() -> None:
    """Rate-limit counters must not leak between tests."""
    try:
        from app.core.redis_client import get_redis

        client = await get_redis()
        await client.flushdb()
    except Exception:  # pragma: no cover - Redis optional for unit tests
        pass


@pytest_asyncio.fixture
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def app_client(session_factory) -> AsyncGenerator[AsyncClient, None]:
    """Full ASGI app with the DB dependency pointed at the test database."""
    from app.database.session import get_db_session
    from app.main import create_app

    application = create_app()

    async def _override() -> AsyncGenerator[AsyncSession, None]:
        session = session_factory()
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    application.dependency_overrides[get_db_session] = _override
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    application.dependency_overrides.clear()


# --- domain fixtures --------------------------------------------------------


@pytest_asyncio.fixture
async def customer_factory(db_session):
    async def _make(
        email: str | None = None, *, password: str = TEST_PASSWORD, active: bool = True
    ) -> tuple[User, Customer]:
        user = User(
            email=email or f"cust-{uuid.uuid4().hex[:10]}@example.com",
            password_hash=hash_password(password),
            is_active=active,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.flush()
        customer = Customer(
            user_id=user.id, first_name="Test", last_name="Customer", is_active=active
        )
        db_session.add(customer)
        await db_session.commit()
        return user, customer

    return _make


@pytest_asyncio.fixture
async def store_factory(db_session):
    async def _make(
        *,
        name: str | None = None,
        email: str | None = None,
        role: Role = Role.STORE_OWNER,
        status: StoreStatus = StoreStatus.ACTIVE,
        is_active: bool = True,
        password: str = TEST_PASSWORD,
        delivery_enabled: bool = False,
        delivery_fee: Decimal = Decimal("0.00"),
        minimum_order_amount: Decimal | None = None,
    ) -> tuple[User, Store, StoreUser]:
        user = User(
            email=email or f"store-{uuid.uuid4().hex[:10]}@example.com",
            password_hash=hash_password(password),
            is_active=True,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.flush()
        store = Store(
            name=name or f"Store {uuid.uuid4().hex[:6]}",
            owner_name="Owner",
            owner_user_id=user.id,
            status=status,
            is_active=is_active,
            whatsapp_number="+201234567890",
        )
        db_session.add(store)
        await db_session.flush()
        membership = StoreUser(
            store_id=store.id, user_id=user.id, role=role, is_active=True
        )
        db_session.add(membership)
        if delivery_enabled or delivery_fee or minimum_order_amount is not None:
            db_session.add(
                StoreDeliverySettings(
                    store_id=store.id,
                    enabled=delivery_enabled,
                    delivery_fee=delivery_fee,
                    minimum_order_amount=minimum_order_amount,
                )
            )
        await db_session.commit()
        return user, store, membership

    return _make


@pytest_asyncio.fixture
async def product_factory(db_session):
    async def _make(
        store_id: uuid.UUID,
        *,
        name: str = "Widget",
        price: Decimal = Decimal("100.00"),
        is_active: bool = True,
        sku: str | None = None,
        stock_quantity: Decimal = Decimal("1000"),
        low_stock_threshold: Decimal | None = None,
        reorder_point: Decimal | None = None,
        track_inventory: bool = True,
    ) -> Product:
        # Stocked by default: stock is hard-blocked at zero, so a product with
        # no explicit stock would make every unrelated order test fail on
        # PRODUCT_OUT_OF_STOCK. Tests that care about stock set it explicitly.
        product = Product(
            store_id=store_id,
            name=name,
            price=price,
            sku=sku or f"SKU-{uuid.uuid4().hex[:8]}",
            is_active=is_active,
            stock_quantity=stock_quantity,
            low_stock_threshold=low_stock_threshold,
            reorder_point=reorder_point,
            track_inventory=track_inventory,
        )
        db_session.add(product)
        await db_session.commit()
        return product

    return _make


def make_store_auth(
    user: User, store: Store, membership: StoreUser
) -> AuthContext:
    """Build an AuthContext for a store_user, as if minted from a real token."""
    return AuthContext(
        user_id=user.id,
        context_type=AuthContextType.STORE_USER,
        role=membership.role,
        token_id=f"test-token-{uuid.uuid4().hex[:8]}",
        store_id=store.id,
        store_user_id=membership.id,
        is_verified=True,
        permissions=permissions_for(membership.role),
    )


def store_auth_token(user: User, store: Store, membership: StoreUser) -> str:
    """Bare JWT for a store_user (e.g. for `?access_token=` query-param tests)."""
    return create_access_token(
        user_id=user.id,
        context_type=AuthContextType.STORE_USER,
        role=membership.role,
        store_id=store.id,
        store_user_id=membership.id,
        is_verified=True,
    )


def store_auth_headers(user: User, store: Store, membership: StoreUser) -> dict:
    """Bearer header for a store_user, minted as a real JWT (API-layer tests)."""
    return {"Authorization": f"Bearer {store_auth_token(user, store, membership)}"}


def customer_auth_headers(user: User, customer: Customer) -> dict:
    """Bearer header for a customer, minted as a real JWT (API-layer tests)."""
    token = create_access_token(
        user_id=user.id,
        context_type=AuthContextType.CUSTOMER,
        role=Role.CUSTOMER,
        customer_id=customer.id,
        is_verified=True,
    )
    return {"Authorization": f"Bearer {token}"}


def make_customer_auth(user: User, customer: Customer) -> AuthContext:
    """Build an AuthContext for a customer, as if minted from a real token."""
    return AuthContext(
        user_id=user.id,
        context_type=AuthContextType.CUSTOMER,
        role=Role.CUSTOMER,
        token_id=f"test-token-{uuid.uuid4().hex[:8]}",
        customer_id=customer.id,
        is_verified=True,
        permissions=frozenset(),
    )


@pytest_asyncio.fixture
async def subscription_plan_factory(db_session):
    async def _make(
        *,
        code: str | None = None,
        name: str = "Basic",
        price: Decimal = Decimal("100.00"),
        billing_period_days: int = 30,
        is_active: bool = True,
    ) -> SubscriptionPlan:
        plan = SubscriptionPlan(
            code=code or f"plan-{uuid.uuid4().hex[:8]}",
            name=name,
            price=price,
            billing_period_days=billing_period_days,
            is_active=is_active,
        )
        db_session.add(plan)
        await db_session.commit()
        return plan

    return _make


@pytest_asyncio.fixture
async def paid_subscription_factory(db_session):
    """Give a store a live (TRIALING, in-window) subscription so it counts as
    the PAID tier for entitlement checks (V1.0.0.4)."""
    from datetime import timedelta

    from app.core.enums import SubscriptionStatus
    from app.models.subscription import Subscription

    async def _make(store_id: uuid.UUID, *, plan_code: str | None = None):
        plan = SubscriptionPlan(
            code=plan_code or f"paid-{uuid.uuid4().hex[:8]}",
            name="Paid",
            price=Decimal("499.00"),
            billing_period_days=30,
            is_active=True,
        )
        db_session.add(plan)
        await db_session.flush()
        now = datetime.now(timezone.utc)
        subscription = Subscription(
            store_id=store_id,
            plan_id=plan.id,
            status=SubscriptionStatus.TRIALING,
            start_at=now - timedelta(days=1),
            end_at=now + timedelta(days=29),
            renewal_at=now + timedelta(days=29),
        )
        db_session.add(subscription)
        await db_session.commit()
        return subscription

    return _make


@pytest_asyncio.fixture
async def chat_session_factory(db_session):
    async def _make(customer_id: uuid.UUID) -> ChatSession:
        now = datetime.now(timezone.utc)
        session = ChatSession(
            customer_id=customer_id,
            expires_at=now + timedelta(minutes=30),
        )
        db_session.add(session)
        await db_session.commit()
        return session

    return _make


@pytest_asyncio.fixture
async def add_store_member(db_session):
    """Add an extra user (e.g. an employee) to an existing store."""

    async def _make(
        store_id: uuid.UUID, role: Role, *, password: str = TEST_PASSWORD
    ) -> tuple[User, StoreUser]:
        user = User(
            email=f"member-{uuid.uuid4().hex[:10]}@example.com",
            password_hash=hash_password(password),
            is_active=True,
            is_verified=True,
        )
        db_session.add(user)
        await db_session.flush()
        membership = StoreUser(
            store_id=store_id, user_id=user.id, role=role, is_active=True
        )
        db_session.add(membership)
        await db_session.commit()
        return user, membership

    return _make
