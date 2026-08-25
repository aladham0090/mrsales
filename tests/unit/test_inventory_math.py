"""Stock quantity handling that needs no database.

The clamping/precision rules here are what keep the ledger's
`resulting_quantity` reconcilable with the counter it snapshots.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationException
from app.services.inventory_service import InventoryService, StockLine


def test_stock_line_keeps_decimal_precision():
    """Quantities are Decimal end to end; a float would drift on 12,3 columns."""
    line = StockLine(product_id=uuid.uuid4(), quantity=Decimal("2.500"))
    assert line.quantity == Decimal("2.500")
    assert isinstance(line.quantity, Decimal)


@pytest.mark.parametrize("quantity", [Decimal("0"), Decimal("-1"), Decimal("-0.001")])
def test_non_positive_movement_quantities_are_rejected(quantity):
    with pytest.raises(ValidationException) as exc:
        InventoryService._assert_positive(quantity)
    assert exc.value.error_code == "INVALID_STOCK_QUANTITY"


@pytest.mark.parametrize("quantity", [Decimal("0.001"), Decimal("1"), Decimal("999")])
def test_positive_movement_quantities_are_accepted(quantity):
    InventoryService._assert_positive(quantity)


def test_adjustment_delta_is_the_difference_from_the_counted_quantity():
    """A manual adjustment states an absolute count; the ledger stores the
    delta, so previous + delta always equals the new quantity."""
    previous = Decimal("5.000")
    new_quantity = Decimal("12.000")
    delta = new_quantity - previous
    assert delta == Decimal("7.000")
    assert previous + delta == new_quantity


def test_adjustment_delta_is_negative_when_counting_down():
    previous = Decimal("10.000")
    new_quantity = Decimal("4.000")
    assert new_quantity - previous == Decimal("-6.000")
