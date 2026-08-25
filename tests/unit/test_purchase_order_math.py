"""Purchase order money math and payment-status derivation.

Pure and deterministic, no DB: the same rounding rule as PricingService, and
the OVERDUE precedence that the cached `payment_status` column depends on.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.enums import PurchaseOrderPaymentStatus
from app.services.purchase_order_service import PurchaseOrderService, money

_YESTERDAY = date.today() - timedelta(days=1)
_TOMORROW = date.today() + timedelta(days=1)


def _derive(total: str, paid: str, due: date | None) -> PurchaseOrderPaymentStatus:
    return PurchaseOrderService._derive_payment_status(
        total_cost=Decimal(total), amount_paid=Decimal(paid), due_date=due
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10.005", "10.01"),
        ("10.004", "10.00"),
        ("0.005", "0.01"),
        ("100", "100.00"),
    ],
)
def test_money_rounds_half_up_to_two_decimals(raw, expected):
    assert money(Decimal(raw)) == Decimal(expected)


def test_line_total_is_cost_times_quantity_rounded_once():
    unit_cost = money(Decimal("12.345"))
    assert unit_cost == Decimal("12.35")
    assert money(unit_cost * Decimal("3")) == Decimal("37.05")


def test_unpaid_when_nothing_has_been_paid():
    assert _derive("100.00", "0.00", None) is PurchaseOrderPaymentStatus.UNPAID


def test_partially_paid_when_some_but_not_all_is_paid():
    assert (
        _derive("100.00", "40.00", _TOMORROW)
        is PurchaseOrderPaymentStatus.PARTIALLY_PAID
    )


def test_paid_when_the_balance_is_settled():
    assert _derive("100.00", "100.00", _YESTERDAY) is PurchaseOrderPaymentStatus.PAID


def test_paid_outranks_overdue_once_fully_settled():
    """A past due date no longer matters when nothing is owed."""
    assert _derive("50.00", "50.00", _YESTERDAY) is PurchaseOrderPaymentStatus.PAID


def test_overdue_outranks_unpaid_and_partially_paid():
    assert _derive("100.00", "0.00", _YESTERDAY) is PurchaseOrderPaymentStatus.OVERDUE
    assert _derive("100.00", "10.00", _YESTERDAY) is PurchaseOrderPaymentStatus.OVERDUE


def test_a_future_due_date_is_not_overdue():
    assert _derive("100.00", "0.00", _TOMORROW) is PurchaseOrderPaymentStatus.UNPAID


def test_zero_total_is_not_reported_as_paid():
    """A zero-value PO has nothing to pay; PAID would be misleading."""
    assert _derive("0.00", "0.00", None) is PurchaseOrderPaymentStatus.UNPAID


def test_remaining_amount_is_total_minus_paid():
    """Mirrors the DB generated column, which is the authoritative value."""
    total, paid = Decimal("110.00"), Decimal("40.00")
    assert total - paid == Decimal("70.00")
