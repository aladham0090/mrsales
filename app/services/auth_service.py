"""Authentication use cases (Sections 6, 18, 28, 29).

Identity separation is the load-bearing rule here: customer registration creates
`users` + `customers`; store registration creates `users` + `stores` +
`store_users(STORE_OWNER)`. A single login issues a token for exactly one of
those contexts, and a refresh can never switch context.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import AuditAction, AuthContextType, Role, StoreStatus, TokenType
from app.core.exceptions import (
    ConflictException,
    ForbiddenException,
    UnauthorizedException,
    ValidationException,
)
from app.core.google_oauth import GoogleProfile, verify_google_id_token
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_for_timing_equalisation,
    hash_password,
    verify_password,
)
from app.models.customer import Customer
from app.models.store import Store
from app.models.store_user import StoreUser
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.store_repository import StoreRepository, StoreUserRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    AccessTokenOnly,
    CustomerAuthResult,
    CustomerIdentity,
    CustomerRegisterRequest,
    StoreAuthResult,
    StoreIdentity,
    StoreRegisterRequest,
    TokenPair,
)
from app.services.login_throttle import LoginThrottle
from app.services.token_service import TokenRevocationService

# One generic message for every credential failure: no user enumeration.
_INVALID_CREDENTIALS = "Email or password is incorrect"


class AuthService:
    """Registration, login, refresh, and logout."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        throttle: LoginThrottle | None = None,
        revocation: TokenRevocationService | None = None,
    ) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._customers = CustomerRepository(session)
        self._stores = StoreRepository(session)
        self._store_users = StoreUserRepository(session)
        self._audit = AuditRepository(session)
        self._throttle = throttle or LoginThrottle()
        self._revocation = revocation or TokenRevocationService()

    # --- registration -------------------------------------------------------

    async def register_customer(
        self, payload: CustomerRegisterRequest, *, ip_address: str | None = None
    ) -> CustomerAuthResult:
        user = await self._create_user(
            email=payload.email, password=payload.password, phone=payload.phone
        )
        customer = Customer(
            user_id=user.id,
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
            email=payload.email,
            address=payload.address,
        )
        self._session.add(customer)
        await self._audit.record(
            action=AuditAction.CUSTOMER_REGISTERED,
            actor_user_id=user.id,
            entity_type="customer",
            entity_id=customer.id,
            ip_address=ip_address,
        )
        await self._commit_or_conflict()

        tokens = self._issue_customer_tokens(user, customer)
        return CustomerAuthResult(
            tokens=tokens, identity=self._customer_identity(user, customer)
        )

    async def register_store_owner(
        self, payload: StoreRegisterRequest, *, ip_address: str | None = None
    ) -> StoreAuthResult:
        """Creates the store and its first STORE_OWNER membership.

        Never creates a `customers` row: a store owner who also wants to shop
        registers separately through the customer flow (Section 6).
        """
        user = await self._create_user(
            email=payload.email, password=payload.password, phone=payload.phone
        )
        store = Store(
            name=payload.store_name,
            description=payload.description,
            owner_name=payload.owner_name,
            owner_user_id=user.id,
            email=payload.email,
            phone=payload.store_phone,
            whatsapp_number=payload.whatsapp_number,
            # New stores start ACTIVE so an unpaid small store can sell
            # immediately (Section 0: free signup). Platform admins may suspend.
            status=StoreStatus.ACTIVE,
            is_active=True,
            is_verified=False,
        )
        self._session.add(store)
        await self._session.flush()

        membership = StoreUser(
            store_id=store.id, user_id=user.id, role=Role.STORE_OWNER, is_active=True
        )
        self._session.add(membership)
        await self._audit.record(
            action=AuditAction.STORE_REGISTERED,
            actor_user_id=user.id,
            store_id=store.id,
            entity_type="store",
            entity_id=store.id,
            metadata={"role": Role.STORE_OWNER.value},
            ip_address=ip_address,
        )
        await self._commit_or_conflict()

        tokens = self._issue_store_tokens(user, store, membership)
        return StoreAuthResult(
            tokens=tokens, identity=self._store_identity(user, store, membership)
        )

    # --- Google Sign-In -------------------------------------------------------

    async def auth_customer_google(
        self, id_token: str, *, ip_address: str | None = None
    ) -> CustomerAuthResult:
        """Logs in an existing customer, or silently registers a new one, from
        a verified Google identity. Google already confirmed the email, so a
        brand-new account starts `is_verified=True` - unlike a password
        signup, which starts unverified."""
        profile = verify_google_id_token(id_token)
        user = await self._users.get_by_email(profile.email)

        if user is not None:
            customer = await self._customers.get_by_user_id(user.id)
            if customer is None or not customer.is_active:
                raise UnauthorizedException(
                    "This Google account has no customer identity",
                    error_code="INVALID_CREDENTIALS",
                )
            await self._finalise_login(user, profile.email, ip_address, store_id=None)
            return CustomerAuthResult(
                tokens=self._issue_customer_tokens(user, customer),
                identity=self._customer_identity(user, customer),
            )

        user = await self._create_google_user(profile)
        customer = Customer(
            user_id=user.id,
            first_name=profile.first_name or profile.email.split("@")[0],
            last_name=profile.last_name,
            email=profile.email,
        )
        self._session.add(customer)
        await self._audit.record(
            action=AuditAction.CUSTOMER_REGISTERED,
            actor_user_id=user.id,
            entity_type="customer",
            entity_id=customer.id,
            metadata={"via": "google"},
            ip_address=ip_address,
        )
        await self._commit_or_conflict()

        return CustomerAuthResult(
            tokens=self._issue_customer_tokens(user, customer),
            identity=self._customer_identity(user, customer),
        )

    async def auth_store_google(
        self,
        id_token: str,
        *,
        store_name: str | None = None,
        ip_address: str | None = None,
    ) -> StoreAuthResult:
        """Logs in an existing store user, or registers a new store owner,
        from a verified Google identity."""
        profile = verify_google_id_token(id_token)
        user = await self._users.get_by_email(profile.email)

        if user is not None:
            memberships = list(await self._store_users.get_active_memberships(user.id))
            if not memberships:
                raise UnauthorizedException(
                    "This Google account has no store identity",
                    error_code="INVALID_CREDENTIALS",
                )
            membership = self._select_membership(memberships, None)
            store = membership.store
            if store is None or not store.is_active:
                raise ForbiddenException(
                    "This store is not currently active", error_code="STORE_INACTIVE"
                )
            await self._finalise_login(user, profile.email, ip_address, store_id=store.id)
            return StoreAuthResult(
                tokens=self._issue_store_tokens(user, store, membership),
                identity=self._store_identity(user, store, membership),
            )

        owner_name = " ".join(
            part for part in [profile.first_name, profile.last_name] if part
        ) or profile.email.split("@")[0]
        resolved_store_name = store_name or f"{owner_name}'s store"

        user = await self._create_google_user(profile)
        store = Store(
            name=resolved_store_name,
            owner_name=owner_name,
            owner_user_id=user.id,
            email=profile.email,
            status=StoreStatus.ACTIVE,
            is_active=True,
            is_verified=False,
        )
        self._session.add(store)
        await self._session.flush()

        membership = StoreUser(
            store_id=store.id, user_id=user.id, role=Role.STORE_OWNER, is_active=True
        )
        self._session.add(membership)
        await self._audit.record(
            action=AuditAction.STORE_REGISTERED,
            actor_user_id=user.id,
            store_id=store.id,
            entity_type="store",
            entity_id=store.id,
            metadata={"role": Role.STORE_OWNER.value, "via": "google"},
            ip_address=ip_address,
        )
        await self._commit_or_conflict()

        return StoreAuthResult(
            tokens=self._issue_store_tokens(user, store, membership),
            identity=self._store_identity(user, store, membership),
        )

    async def _create_google_user(self, profile: GoogleProfile) -> User:
        """A Google-authenticated user still needs a `password_hash` (the
        column is NOT NULL) even though they will never use it - a random,
        unguessable value keeps password login structurally impossible for
        this account without weakening the schema for everyone else."""
        user = User(
            email=profile.email,
            password_hash=hash_password(f"{uuid.uuid4().hex}Aa1!{uuid.uuid4().hex}"),
            is_active=True,
            # Google already verified this email address.
            is_verified=profile.email_verified,
        )
        self._session.add(user)
        await self._session.flush()
        return user

    # --- login --------------------------------------------------------------

    async def login_customer(
        self, email: str, password: str, *, ip_address: str | None = None
    ) -> CustomerAuthResult:
        user = await self._authenticate(email, password, ip_address=ip_address)
        customer = await self._customers.get_by_user_id(user.id)
        if customer is None or not customer.is_active:
            # This account has no (active) customer identity. Same generic
            # message so the store/customer split is not an enumeration oracle.
            await self._record_failed_login(email, ip_address, reason="no_customer_identity")
            raise UnauthorizedException(_INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS")

        await self._finalise_login(user, email, ip_address, store_id=None)
        return CustomerAuthResult(
            tokens=self._issue_customer_tokens(user, customer),
            identity=self._customer_identity(user, customer),
        )

    async def login_store_user(
        self,
        email: str,
        password: str,
        *,
        store_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> StoreAuthResult:
        user = await self._authenticate(email, password, ip_address=ip_address)
        memberships = list(await self._store_users.get_active_memberships(user.id))
        if not memberships:
            await self._record_failed_login(email, ip_address, reason="no_store_identity")
            raise UnauthorizedException(_INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS")

        membership = self._select_membership(memberships, store_id)
        store = membership.store
        if store is None or not store.is_active:
            raise ForbiddenException(
                "This store is not currently active", error_code="STORE_INACTIVE"
            )

        await self._finalise_login(user, email, ip_address, store_id=store.id)
        return StoreAuthResult(
            tokens=self._issue_store_tokens(user, store, membership),
            identity=self._store_identity(user, store, membership),
        )

    def _select_membership(
        self, memberships: list[StoreUser], store_id: uuid.UUID | None
    ) -> StoreUser:
        if store_id is not None:
            for membership in memberships:
                if membership.store_id == store_id:
                    return membership
            # Requesting a store you are not a member of is a 403, never a token.
            raise ForbiddenException(
                "You do not have access to that store",
                error_code="STORE_MEMBERSHIP_REQUIRED",
            )
        if len(memberships) > 1:
            raise ValidationException(
                "You belong to multiple stores; specify store_id",
                error_code="STORE_SELECTION_REQUIRED",
                details={
                    "stores": [
                        {
                            "store_id": str(m.store_id),
                            "store_name": m.store.name if m.store else None,
                            "role": m.role.value,
                        }
                        for m in memberships
                    ]
                },
            )
        return memberships[0]

    # --- refresh / logout ---------------------------------------------------

    async def refresh_access_token(self, refresh_token: str) -> AccessTokenOnly:
        """Mints a new access token in the SAME context as the refresh token."""
        payload = decode_token(refresh_token, expected_type=TokenType.REFRESH)
        token_id = str(payload.get("jti", ""))
        if await self._revocation.is_revoked(token_id):
            raise UnauthorizedException(
                "Token is no longer valid", error_code="TOKEN_REVOKED"
            )

        context_type = self._context_from_payload(payload)
        user = await self._users.get(uuid.UUID(payload["sub"]))
        if user is None or not user.is_active:
            raise UnauthorizedException(
                "Account is not active", error_code="ACCOUNT_INACTIVE"
            )

        if context_type is AuthContextType.CUSTOMER:
            customer = await self._customers.get_by_user_id(user.id)
            if customer is None or not customer.is_active:
                raise UnauthorizedException(
                    "Customer identity is not active", error_code="ACCOUNT_INACTIVE"
                )
            # Re-derive claims from the database, never from the token body.
            access_token = create_access_token(
                user_id=user.id,
                context_type=AuthContextType.CUSTOMER,
                role=Role.CUSTOMER,
                customer_id=customer.id,
                is_verified=user.is_verified,
            )
            role = Role.CUSTOMER
        else:
            store_id = uuid.UUID(str(payload["sid"]))
            membership = await self._store_users.get_membership(user.id, store_id)
            if membership is None:
                raise ForbiddenException(
                    "Store membership is no longer active",
                    error_code="STORE_MEMBERSHIP_REQUIRED",
                )
            if membership.store is None or not membership.store.is_active:
                raise ForbiddenException(
                    "This store is not currently active", error_code="STORE_INACTIVE"
                )
            access_token = create_access_token(
                user_id=user.id,
                context_type=AuthContextType.STORE_USER,
                role=membership.role,
                store_id=store_id,
                store_user_id=membership.id,
                is_verified=user.is_verified,
            )
            role = membership.role

        return AccessTokenOnly(
            access_token=access_token,
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
            context=context_type,
            role=role,
        )

    async def logout(
        self,
        *,
        access_token_id: str,
        access_token_expires_at: int,
        refresh_token: str | None = None,
        actor_user_id: uuid.UUID | None = None,
        store_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> None:
        await self._revocation.revoke(
            access_token_id, expires_at_epoch=access_token_expires_at
        )
        if refresh_token:
            try:
                await self._revocation.revoke_token(
                    refresh_token, token_type=TokenType.REFRESH
                )
            except UnauthorizedException:
                # An already-invalid refresh token is not a logout failure.
                pass
        await self._audit.record(
            action=AuditAction.LOGOUT,
            actor_user_id=actor_user_id,
            store_id=store_id,
            entity_type="user",
            entity_id=actor_user_id,
            ip_address=ip_address,
        )
        await self._session.commit()

    # --- password change --------------------------------------------------

    async def change_password(
        self,
        *,
        user_id: uuid.UUID,
        old_password: str,
        new_password: str,
        ip_address: str | None = None,
    ) -> None:
        """Verifies `old_password` against the stored hash and, if it
        matches, replaces it with `new_password`. Works in any auth context
        (customer or store user) — the identity comes from the token, never
        the body."""
        user = await self._users.get(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedException(
                "Account is not active", error_code="ACCOUNT_INACTIVE"
            )
        if not verify_password(old_password, user.password_hash):
            raise UnauthorizedException(
                "Current password is incorrect",
                error_code="INVALID_CREDENTIALS",
            )
        if verify_password(new_password, user.password_hash):
            raise ValidationException(
                "New password must be different from the current one",
                error_code="PASSWORD_UNCHANGED",
            )
        # hash_password validates strength first, so a weak new password
        # never gets persisted.
        user.password_hash = hash_password(new_password)
        await self._audit.record(
            action=AuditAction.PASSWORD_CHANGED,
            actor_user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            ip_address=ip_address,
        )
        await self._session.commit()

    # --- internals ----------------------------------------------------------

    async def _create_user(
        self, *, email: str, password: str, phone: str | None
    ) -> User:
        normalised_email = email.strip().lower()
        if await self._users.email_exists(normalised_email):
            raise ConflictException(
                "An account with this email already exists",
                error_code="EMAIL_ALREADY_REGISTERED",
            )
        if phone and await self._users.phone_exists(phone):
            raise ConflictException(
                "An account with this phone number already exists",
                error_code="PHONE_ALREADY_REGISTERED",
            )
        # hash_password validates strength first, so a weak password never hashes.
        user = User(
            email=normalised_email,
            phone=phone,
            password_hash=hash_password(password),
            is_active=True,
            is_verified=False,
        )
        self._session.add(user)
        await self._session.flush()
        return user

    async def _authenticate(
        self, email: str, password: str, *, ip_address: str | None
    ) -> User:
        await self._throttle.assert_allowed(email, ip_address)
        user = await self._users.get_by_email(email)
        if user is None:
            # Hash the supplied password anyway so an unknown email costs the
            # same wall-clock time as a wrong password (timing side channel).
            hash_for_timing_equalisation(password)
            await self._record_failed_login(email, ip_address, reason="unknown_email")
            raise UnauthorizedException(
                _INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS"
            )
        if not verify_password(password, user.password_hash):
            await self._record_failed_login(
                email, ip_address, reason="bad_password", user_id=user.id
            )
            raise UnauthorizedException(
                _INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS"
            )
        if not user.is_active:
            await self._record_failed_login(
                email, ip_address, reason="inactive_account", user_id=user.id
            )
            raise UnauthorizedException(
                _INVALID_CREDENTIALS, error_code="INVALID_CREDENTIALS"
            )
        return user

    async def _record_failed_login(
        self,
        email: str,
        ip_address: str | None,
        *,
        reason: str,
        user_id: uuid.UUID | None = None,
    ) -> None:
        await self._throttle.record_failure(email, ip_address)
        # The audit row records the reason but never the attempted password.
        await self._audit.record(
            action=AuditAction.LOGIN_FAILED,
            actor_user_id=user_id,
            entity_type="user",
            entity_id=user_id,
            metadata={"reason": reason},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def _finalise_login(
        self,
        user: User,
        email: str,
        ip_address: str | None,
        *,
        store_id: uuid.UUID | None,
    ) -> None:
        now = datetime.now(timezone.utc)
        await self._users.touch_last_login(user.id, now)
        user.last_login_at = now
        await self._audit.record(
            action=AuditAction.LOGIN,
            actor_user_id=user.id,
            store_id=store_id,
            entity_type="user",
            entity_id=user.id,
            metadata={
                "context": "store_user" if store_id else "customer",
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        await self._throttle.clear(email, ip_address)

    async def _commit_or_conflict(self) -> None:
        """Unique-constraint races become a 409, not a 500."""
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                "An account with these details already exists",
                error_code="ACCOUNT_ALREADY_EXISTS",
            ) from exc

    @staticmethod
    def _context_from_payload(payload: dict) -> AuthContextType:
        try:
            return AuthContextType(payload["ctx"])
        except (KeyError, ValueError) as exc:
            raise UnauthorizedException(
                "Token is invalid", error_code="TOKEN_INVALID"
            ) from exc

    @staticmethod
    def _issue_customer_tokens(user: User, customer: Customer) -> TokenPair:
        return TokenPair(
            access_token=create_access_token(
                user_id=user.id,
                context_type=AuthContextType.CUSTOMER,
                role=Role.CUSTOMER,
                customer_id=customer.id,
                is_verified=user.is_verified,
            ),
            refresh_token=create_refresh_token(
                user_id=user.id,
                context_type=AuthContextType.CUSTOMER,
                role=Role.CUSTOMER,
                customer_id=customer.id,
            ),
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
            context=AuthContextType.CUSTOMER,
            role=Role.CUSTOMER,
        )

    @staticmethod
    def _issue_store_tokens(
        user: User, store: Store, membership: StoreUser
    ) -> TokenPair:
        return TokenPair(
            access_token=create_access_token(
                user_id=user.id,
                context_type=AuthContextType.STORE_USER,
                role=membership.role,
                store_id=store.id,
                store_user_id=membership.id,
                is_verified=user.is_verified,
            ),
            refresh_token=create_refresh_token(
                user_id=user.id,
                context_type=AuthContextType.STORE_USER,
                role=membership.role,
                store_id=store.id,
                store_user_id=membership.id,
            ),
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
            context=AuthContextType.STORE_USER,
            role=membership.role,
        )

    @staticmethod
    def _customer_identity(user: User, customer: Customer) -> CustomerIdentity:
        return CustomerIdentity(
            user_id=user.id,
            customer_id=customer.id,
            email=user.email,
            first_name=customer.first_name,
            last_name=customer.last_name,
            is_verified=user.is_verified,
        )

    @staticmethod
    def _store_identity(
        user: User, store: Store, membership: StoreUser
    ) -> StoreIdentity:
        return StoreIdentity(
            user_id=user.id,
            store_id=store.id,
            store_user_id=membership.id,
            store_name=store.name,
            email=user.email,
            role=membership.role,
            is_verified=user.is_verified,
        )
