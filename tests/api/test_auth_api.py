"""Phase 3: authentication and RBAC over the real HTTP layer + real Postgres."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import settings
from app.core.enums import AuthContextType, Role, TokenType
from app.core.security import create_access_token, create_refresh_token
from tests.conftest import TEST_PASSWORD

pytestmark = pytest.mark.asyncio

REGISTER_CUSTOMER = "/api/v1/auth/register/customer"
REGISTER_STORE = "/api/v1/auth/register/store"
CUSTOMER_LOGIN = "/api/v1/auth/customer/login"
STORE_LOGIN = "/api/v1/auth/store/login"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/auth/me"


def _customer_payload(email: str = "buyer@example.com") -> dict:
    return {
        "email": email,
        "password": TEST_PASSWORD,
        "first_name": "Buyer",
        "last_name": "One",
    }


def _store_payload(email: str = "owner@example.com") -> dict:
    return {
        "email": email,
        "password": TEST_PASSWORD,
        "store_name": "Nile Grocers",
        "owner_name": "Ahmed",
    }


async def test_register_customer_creates_customer_context_token(app_client):
    response = await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["error"] is None if "error" in body else True
    tokens = body["data"]["tokens"]
    assert tokens["context"] == AuthContextType.CUSTOMER.value
    assert tokens["role"] == Role.CUSTOMER.value

    claims = jwt.decode(
        tokens["access_token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    assert claims["ctx"] == "customer"
    assert "cid" in claims
    # Identity separation: no store claim may ride along.
    assert "sid" not in claims


async def test_register_store_owner_creates_store_context_token(app_client):
    response = await app_client.post(REGISTER_STORE, json=_store_payload())

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["identity"]["role"] == Role.STORE_OWNER.value
    claims = jwt.decode(
        data["tokens"]["access_token"],
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
    )
    assert claims["ctx"] == "store_user"
    assert "sid" in claims
    assert "cid" not in claims


async def test_store_registration_does_not_create_customer_identity(app_client):
    await app_client.post(REGISTER_STORE, json=_store_payload("dual@example.com"))

    # The same human cannot log in as a customer without registering as one.
    response = await app_client.post(
        CUSTOMER_LOGIN, json={"email": "dual@example.com", "password": TEST_PASSWORD}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_duplicate_email_is_conflict(app_client):
    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    response = await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


async def test_weak_password_is_rejected(app_client):
    payload = _customer_payload("weak@example.com") | {"password": "alllowercase"}
    response = await app_client.post(REGISTER_CUSTOMER, json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "WEAK_PASSWORD"


async def test_customer_login_success(app_client):
    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())

    response = await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": TEST_PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["data"]["tokens"]["access_token"]


async def test_login_updates_last_login_at(app_client, db_session):
    from sqlalchemy import select

    from app.models.user import User

    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": TEST_PASSWORD}
    )

    user = (
        await db_session.execute(select(User).where(User.email == "buyer@example.com"))
    ).scalar_one()
    assert user.last_login_at is not None


async def test_login_writes_audit_log(app_client, db_session):
    from app.core.enums import AuditAction
    from app.repositories.audit_repository import AuditRepository

    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": TEST_PASSWORD}
    )

    entries = await AuditRepository(db_session).list_by_action(AuditAction.LOGIN)
    assert len(entries) == 1


async def test_wrong_password_is_rejected_without_user_enumeration(app_client):
    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())

    wrong_password = await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": "WrongPassw0rd"}
    )
    unknown_email = await app_client.post(
        CUSTOMER_LOGIN, json={"email": "nobody@example.com", "password": "WrongPassw0rd"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    # Byte-identical bodies: the response cannot be used to probe for accounts.
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["message"] == "Email or password is incorrect"


async def test_failed_login_is_audited(app_client, db_session):
    from app.core.enums import AuditAction
    from app.repositories.audit_repository import AuditRepository

    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": "WrongPassw0rd"}
    )

    entries = await AuditRepository(db_session).list_by_action(AuditAction.LOGIN_FAILED)
    assert len(entries) == 1
    assert entries[0].meta["reason"] == "bad_password"


async def test_login_rate_limit_blocks_after_threshold(app_client):
    await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())

    statuses = []
    for _ in range(settings.login_rate_limit_max_attempts + 1):
        response = await app_client.post(
            CUSTOMER_LOGIN,
            json={"email": "buyer@example.com", "password": "WrongPassw0rd"},
        )
        statuses.append(response.status_code)

    assert statuses[0] == 401
    assert statuses[-1] == 429
    # Even the correct password is refused while throttled.
    blocked = await app_client.post(
        CUSTOMER_LOGIN, json={"email": "buyer@example.com", "password": TEST_PASSWORD}
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "LOGIN_RATE_LIMITED"


async def test_refresh_returns_new_access_token(app_client):
    registered = await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    refresh_token = registered.json()["data"]["tokens"]["refresh_token"]

    response = await app_client.post(REFRESH, json={"refresh_token": refresh_token})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["context"] == "customer"
    claims = jwt.decode(
        data["access_token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    assert claims["typ"] == TokenType.ACCESS.value


async def test_refresh_rejects_an_access_token(app_client):
    registered = await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    access_token = registered.json()["data"]["tokens"]["access_token"]

    response = await app_client.post(REFRESH, json={"refresh_token": access_token})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


async def test_refresh_cannot_switch_context(app_client):
    """A store refresh token can only ever mint a store access token."""
    registered = await app_client.post(REGISTER_STORE, json=_store_payload())
    refresh_token = registered.json()["data"]["tokens"]["refresh_token"]

    response = await app_client.post(REFRESH, json={"refresh_token": refresh_token})

    assert response.json()["data"]["context"] == "store_user"


async def test_expired_access_token_is_rejected(app_client, customer_factory):
    user, customer = await customer_factory()
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "ctx": "customer",
            "role": Role.CUSTOMER.value,
            "typ": TokenType.ACCESS.value,
            "cid": str(customer.id),
            "jti": uuid.uuid4().hex,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )

    response = await app_client.get(ME, headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_token_signed_with_wrong_secret_is_rejected(app_client, customer_factory):
    user, customer = await customer_factory()
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "ctx": "customer",
            "role": Role.CUSTOMER.value,
            "typ": TokenType.ACCESS.value,
            "cid": str(customer.id),
            "jti": uuid.uuid4().hex,
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
        },
        "an-attacker-chosen-secret",
        algorithm="HS256",
    )

    response = await app_client.get(ME, headers={"Authorization": f"Bearer {forged}"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


async def test_missing_token_is_401(app_client):
    response = await app_client.get(ME)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "MISSING_CREDENTIALS"


async def test_logout_revokes_the_access_token(app_client):
    registered = await app_client.post(REGISTER_CUSTOMER, json=_customer_payload())
    tokens = registered.json()["data"]["tokens"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    logged_out = await app_client.post("/api/v1/auth/logout", json={}, headers=headers)
    assert logged_out.status_code == 200

    after = await app_client.get(ME, headers=headers)
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "TOKEN_REVOKED"


async def test_store_login_requires_store_selection_when_ambiguous(
    app_client, store_factory, add_store_member, db_session
):
    from app.models.store_user import StoreUser

    owner, store_a, _ = await store_factory(email="multi@example.com")
    _, store_b, _ = await store_factory()
    db_session.add(
        StoreUser(
            store_id=store_b.id, user_id=owner.id, role=Role.STORE_MANAGER, is_active=True
        )
    )
    await db_session.commit()

    response = await app_client.post(
        STORE_LOGIN, json={"email": "multi@example.com", "password": TEST_PASSWORD}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "STORE_SELECTION_REQUIRED"


async def test_store_login_rejects_a_store_the_user_does_not_belong_to(
    app_client, store_factory
):
    await store_factory(email="owner-a@example.com")
    _, other_store, _ = await store_factory()

    response = await app_client.post(
        STORE_LOGIN,
        json={
            "email": "owner-a@example.com",
            "password": TEST_PASSWORD,
            "store_id": str(other_store.id),
        },
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_MEMBERSHIP_REQUIRED"


async def test_customer_token_rejected_on_store_context_endpoint(
    app_client, customer_factory
):
    """Identity separation enforced by the dependency, not by the route."""
    from app.dependencies import require_store_user
    from fastapi import Depends, FastAPI

    _, customer = await customer_factory()
    token = create_access_token(
        user_id=customer.user_id,
        context_type=AuthContextType.CUSTOMER,
        role=Role.CUSTOMER,
        customer_id=customer.id,
    )

    # Probe the dependency through a throwaway app so this test does not depend
    # on Phase 6 routes existing yet.
    from app.core.exceptions import register_exception_handlers
    from httpx import ASGITransport, AsyncClient

    probe = FastAPI()
    register_exception_handlers(probe)

    @probe.get("/store-only")
    async def store_only(auth=Depends(require_store_user)) -> dict:
        return {"store_id": str(auth.store_id)}

    async with AsyncClient(
        transport=ASGITransport(app=probe), base_url="http://probe"
    ) as client:
        response = await client.get(
            "/store-only", headers={"Authorization": f"Bearer {token}"}
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "STORE_CONTEXT_REQUIRED"


async def test_store_token_rejected_on_customer_context_endpoint(
    app_client, store_factory
):
    from fastapi import Depends, FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.core.exceptions import register_exception_handlers
    from app.dependencies import require_customer

    user, store, membership = await store_factory()
    token = create_access_token(
        user_id=user.id,
        context_type=AuthContextType.STORE_USER,
        role=Role.STORE_OWNER,
        store_id=store.id,
        store_user_id=membership.id,
    )

    probe = FastAPI()
    register_exception_handlers(probe)

    @probe.get("/customer-only")
    async def customer_only(auth=Depends(require_customer)) -> dict:
        return {"customer_id": str(auth.customer_id)}

    async with AsyncClient(
        transport=ASGITransport(app=probe), base_url="http://probe"
    ) as client:
        response = await client.get(
            "/customer-only", headers={"Authorization": f"Bearer {token}"}
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CUSTOMER_CONTEXT_REQUIRED"


async def test_me_reports_permissions_for_the_role(app_client, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    token = create_access_token(
        user_id=user.id,
        context_type=AuthContextType.STORE_USER,
        role=Role.STORE_EMPLOYEE,
        store_id=store.id,
        store_user_id=membership.id,
    )

    response = await app_client.get(ME, headers={"Authorization": f"Bearer {token}"})

    permissions = response.json()["data"]["permissions"]
    assert "product:read" in permissions
    # An employee holds no discount-write permission (ARCHITECTURE.md section 5).
    assert "discount:write" not in permissions


async def test_refresh_token_of_deactivated_user_is_rejected(
    app_client, customer_factory, db_session
):
    user, customer = await customer_factory()
    refresh_token = create_refresh_token(
        user_id=user.id,
        context_type=AuthContextType.CUSTOMER,
        role=Role.CUSTOMER,
        customer_id=customer.id,
    )
    user.is_active = False
    db_session.add(user)
    await db_session.commit()

    response = await app_client.post(REFRESH, json={"refresh_token": refresh_token})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"


async def test_health_endpoint_uses_the_envelope(app_client):
    response = await app_client.get("/health")

    body = response.json()
    assert response.status_code == 200
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
