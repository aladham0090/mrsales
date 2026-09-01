"""PosShiftService against the real database (V1.0.0.5).

Focus: one open shift per employee (DB-enforced), several employees can each
hold one at once, POS orders rung during a shift roll into its report on
close (completed vs voided vs total), and orders rung with no open shift are
excluded.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.enums import PaymentMethod, Role, ShiftStatus
from app.core.exceptions import BusinessRuleException, ForbiddenException
from app.schemas.pos_order import PosOrderCreateRequest
from app.schemas.pricing import CartLineInput
from app.services.pos_order_service import PosOrderService
from app.services.pos_shift_service import PosShiftService
from tests.conftest import make_store_auth

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _req(payment_method, *lines, key=None):
    return PosOrderCreateRequest(
        items=[CartLineInput(product_id=pid, quantity=q) for pid, q in lines],
        payment_method=payment_method,
        idempotency_key=key or str(uuid.uuid4()),
    )


async def test_open_then_second_open_is_rejected(db_session, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    auth = make_store_auth(user, store, membership)
    svc = PosShiftService(db_session)

    shift = await svc.open(auth)
    assert shift.status is ShiftStatus.RUNNING
    assert shift.employee_user_id == user.id

    with pytest.raises(BusinessRuleException) as exc:
        await svc.open(auth)
    assert exc.value.error_code == "POS_SHIFT_ALREADY_OPEN"


async def test_two_employees_can_each_hold_an_open_shift(
    db_session, store_factory, add_store_member
):
    owner_user, store, owner_membership = await store_factory()
    e1_user, e1_membership = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    e2_user, e2_membership = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    svc = PosShiftService(db_session)

    s1 = await svc.open(make_store_auth(e1_user, store, e1_membership))
    s2 = await svc.open(make_store_auth(e2_user, store, e2_membership))

    assert s1.id != s2.id
    assert s1.status is ShiftStatus.RUNNING
    assert s2.status is ShiftStatus.RUNNING


async def test_reopen_after_close_is_allowed(db_session, store_factory):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    auth = make_store_auth(user, store, membership)
    svc = PosShiftService(db_session)

    first = await svc.open(auth)
    await svc.close(auth, first.id)
    second = await svc.open(auth)

    assert second.id != first.id
    assert second.status is ShiftStatus.RUNNING


async def test_close_freezes_the_report_from_shift_orders(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    auth = make_store_auth(user, store, membership)
    p = await product_factory(
        store.id, name="Mug", price=Decimal("50.00"),
        stock_quantity=Decimal("100"),
    )
    shift_svc = PosShiftService(db_session)
    pos_svc = PosOrderService(db_session)

    shift = await shift_svc.open(auth)

    # Two cash sales complete; one card sale stays PENDING.
    o1, _ = await pos_svc.create(auth, _req(PaymentMethod.CASH, (p.id, 2)))
    o2, _ = await pos_svc.create(auth, _req(PaymentMethod.CASH, (p.id, 1)))
    card, _ = await pos_svc.create(auth, _req(PaymentMethod.CARD, (p.id, 1)))
    assert o1.shift_id == shift.id
    assert card.shift_id == shift.id

    # Void one completed sale.
    await pos_svc.void(auth, o2.id)

    closed = await shift_svc.close(auth, shift.id)

    assert closed.status is ShiftStatus.ENDED
    assert closed.ended_at is not None
    assert closed.orders_total == 3          # 2 cash + 1 card
    assert closed.orders_completed == 1      # o1 (o2 was voided)
    assert closed.orders_voided == 1         # o2
    assert closed.gross_sales == Decimal("100.00")   # o1: 2 * 50
    assert closed.net_sales == Decimal("50.00")      # 100 gross - 50 voided (o2: 1 * 50)


async def test_orders_rung_without_an_open_shift_are_excluded(
    db_session, store_factory, product_factory
):
    user, store, membership = await store_factory(role=Role.STORE_EMPLOYEE)
    auth = make_store_auth(user, store, membership)
    p = await product_factory(
        store.id, name="Pen", price=Decimal("10.00"),
        stock_quantity=Decimal("100"),
    )
    shift_svc = PosShiftService(db_session)
    pos_svc = PosOrderService(db_session)

    # No shift open yet.
    orphan, _ = await pos_svc.create(auth, _req(PaymentMethod.CASH, (p.id, 5)))
    assert orphan.shift_id is None

    shift = await shift_svc.open(auth)
    during, _ = await pos_svc.create(auth, _req(PaymentMethod.CASH, (p.id, 1)))
    assert during.shift_id == shift.id

    closed = await shift_svc.close(auth, shift.id)
    assert closed.orders_total == 1
    assert closed.gross_sales == Decimal("10.00")


async def test_close_someone_elses_shift_is_forbidden(
    db_session, store_factory, add_store_member
):
    owner_user, store, owner_membership = await store_factory()
    e1_user, e1_membership = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    e2_user, e2_membership = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    svc = PosShiftService(db_session)

    s1 = await svc.open(make_store_auth(e1_user, store, e1_membership))

    with pytest.raises(ForbiddenException) as exc:
        await svc.close(
            make_store_auth(e2_user, store, e2_membership), s1.id
        )
    assert exc.value.error_code == "POS_SHIFT_NOT_OWNER"


async def test_report_owner_sees_any_employee_sees_only_own(
    db_session, store_factory, add_store_member, product_factory
):
    owner_user, store, owner_membership = await store_factory()
    owner_auth = make_store_auth(owner_user, store, owner_membership)
    e_user, e_membership = await add_store_member(store.id, Role.STORE_EMPLOYEE)
    e_auth = make_store_auth(e_user, store, e_membership)
    other_user, other_membership = await add_store_member(
        store.id, Role.STORE_EMPLOYEE
    )
    other_auth = make_store_auth(other_user, store, other_membership)
    svc = PosShiftService(db_session)

    shift = await svc.open(e_auth)

    # The owner has report:read -> can view it.
    owner_view = await svc.report(owner_auth, shift.id)
    assert owner_view.shift.id == shift.id
    assert owner_view.employee_name == e_user.email

    # The shift owner can view their own.
    own_view = await svc.report(e_auth, shift.id)
    assert own_view.shift.id == shift.id

    # A different employee cannot.
    with pytest.raises(ForbiddenException) as exc:
        await svc.report(other_auth, shift.id)
    assert exc.value.error_code == "POS_SHIFT_REPORT_FORBIDDEN"
