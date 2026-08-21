"""CustomerService — Section 6.

A customer may only ever read or modify their own profile: there is no method
here that takes a customer id from a request. Deactivation keeps history
(Section 6: "keep the user logs and history").
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    UnauthorizedException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository
from app.repositories.user_repository import UserRepository
from app.schemas.customer import CustomerUpdateRequest


class CustomerNotFoundException(NotFoundException):
    error_code = "CUSTOMER_NOT_FOUND"
    default_message = "Customer profile was not found"


class CustomerService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._customers = CustomerRepository(session)
        self._users = UserRepository(session)

    async def get_own_profile(self, auth: AuthContext) -> Customer:
        """Scoped by the token's `customer_id`, never by a path parameter."""
        customer = await self._customers.get(auth.require_customer_id())
        if customer is None:
            raise CustomerNotFoundException()
        return customer

    async def update_own_profile(
        self, auth: AuthContext, payload: CustomerUpdateRequest
    ) -> Customer:
        customer = await self.get_own_profile(auth)
        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")

        # A profile phone number that already belongs to another *account* is a
        # conflict; the same number on the same user's account is fine.
        new_phone = values.get("phone")
        if new_phone:
            owner = await self._users.get_by_phone(new_phone)
            if owner is not None and owner.id != customer.user_id:
                raise ConflictException(
                    "That phone number is already in use",
                    error_code="PHONE_ALREADY_REGISTERED",
                )

        await self._customers.update_fields(customer, values)
        await self._session.commit()
        return customer

    async def deactivate_own_account(self, auth: AuthContext) -> Customer:
        """Soft deactivation: orders, sessions and audit history are preserved."""
        customer = await self.get_own_profile(auth)
        await self._customers.update_fields(customer, {"is_active": False})
        await self._session.commit()
        return customer

    async def assert_active_customer(self, auth: AuthContext) -> Customer:
        """Gate for order/chat flows: a deactivated customer cannot transact."""
        customer = await self._customers.get_active(auth.require_customer_id())
        if customer is None:
            raise UnauthorizedException(
                "Customer account is not active", error_code="ACCOUNT_INACTIVE"
            )
        return customer
