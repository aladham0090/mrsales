"""PurchaseOrderService.

The purchasing lifecycle: draft -> sent -> (partially) received, with a
payment ledger alongside. Two operations are the money/stock-critical ones and
are transactional end to end:

* `receive()` — updates received quantities, increments stock, writes one
  ledger row per line, and recomputes status, all in one transaction; a
  failure anywhere rolls back the whole receipt.
* `record_payment()` — inserts a payment row and claims the payment headroom
  with a single conditional UPDATE in the same transaction, so a concurrent
  double payment cannot overpay.

Client-submitted totals are ignored entirely: `subtotal`/`total_cost` are
recomputed from the line items, the same rule as order creation.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AuditAction,
    PurchaseOrderPaymentStatus,
    PurchaseOrderStatus,
)
from app.core.exceptions import (
    BusinessRuleException,
    ConflictException,
    InvalidStateTransitionException,
    ProductNotFoundException,
    PurchaseOrderNotFoundException,
    SupplierNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderPayment,
)
from app.repositories.audit_repository import AuditRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.purchase_order_repository import (
    PurchaseOrderItemRepository,
    PurchaseOrderPaymentRepository,
    PurchaseOrderRepository,
)
from app.repositories.supplier_repository import (
    ProductSupplierRepository,
    SupplierRepository,
)
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderReceiveRequest,
)
from app.services.inventory_service import InventoryService

_MONEY = Decimal("0.01")
_ZERO = Decimal("0.00")
# Retries for the store-sequential PO number race, same shape as order
# idempotency: the unique constraint is what actually enforces uniqueness.
_PO_NUMBER_RETRIES = 5

# Only a PO that has been sent but is not yet fully received can take a receipt.
_RECEIVABLE_STATUSES = frozenset(
    {PurchaseOrderStatus.SENT, PurchaseOrderStatus.PARTIALLY_RECEIVED}
)
# Nothing has physically arrived yet, so cancelling leaves no stock behind.
_CANCELLABLE_STATUSES = frozenset(
    {PurchaseOrderStatus.DRAFT, PurchaseOrderStatus.SENT}
)


def money(value: Decimal) -> Decimal:
    """Round half-up to 2 decimals, matching PricingService's only rule."""
    return Decimal(value).quantize(_MONEY, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class _ResolvedLine:
    """One server-priced purchase order line."""

    product_id: uuid.UUID
    quantity_ordered: Decimal
    unit_cost: Decimal
    line_total: Decimal


class PurchaseOrderService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._orders = PurchaseOrderRepository(session)
        self._items = PurchaseOrderItemRepository(session)
        self._payments = PurchaseOrderPaymentRepository(session)
        self._suppliers = SupplierRepository(session)
        self._links = ProductSupplierRepository(session)
        self._products = ProductRepository(session)
        self._inventory = InventoryService(session)
        self._audit = AuditRepository(session)

    # --- creation -----------------------------------------------------------

    async def create_draft(
        self,
        auth: AuthContext,
        payload: PurchaseOrderCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        store_id = auth.require_store_id()
        supplier = await self._suppliers.get_for_store(payload.supplier_id, store_id)
        if supplier is None:
            raise SupplierNotFoundException()
        if not supplier.is_active:
            raise BusinessRuleException(
                "This supplier is deactivated",
                error_code="SUPPLIER_INACTIVE",
            )

        items = await self._build_items(store_id, supplier.id, payload)
        subtotal = money(sum((item.line_total for item in items), _ZERO))
        tax_total = money(payload.tax_total)
        total_cost = money(subtotal + tax_total)

        for attempt in range(_PO_NUMBER_RETRIES):
            purchase_order = PurchaseOrder(
                store_id=store_id,
                supplier_id=supplier.id,
                po_number=await self._orders.next_po_number(store_id),
                status=PurchaseOrderStatus.DRAFT,
                payment_status=PurchaseOrderPaymentStatus.UNPAID,
                subtotal=subtotal,
                tax_total=tax_total,
                total_cost=total_cost,
                amount_paid=_ZERO,
                due_date=payload.due_date,
                expected_delivery_date=payload.expected_delivery_date,
                notes=payload.notes,
                created_by_user_id=auth.user_id,
            )
            purchase_order.items = [
                PurchaseOrderItem(
                    product_id=item.product_id,
                    quantity_ordered=item.quantity_ordered,
                    quantity_received=_ZERO,
                    unit_cost=item.unit_cost,
                    line_total=item.line_total,
                )
                for item in items
            ]
            self._session.add(purchase_order)
            try:
                await self._session.flush()
                break
            except IntegrityError:
                # Lost the PO-number race to a concurrent create; recompute the
                # next number and try again (uq_purchase_orders_store_number is
                # what actually guarantees uniqueness).
                await self._session.rollback()
                if attempt == _PO_NUMBER_RETRIES - 1:
                    raise ConflictException(
                        "Could not allocate a purchase order number; please retry",
                        error_code="PO_NUMBER_CONFLICT",
                    ) from None
                items = await self._build_items(store_id, supplier.id, payload)

        await self._audit.record(
            action=AuditAction.PURCHASE_ORDER_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            metadata={
                "po_number": purchase_order.po_number,
                "supplier_id": str(supplier.id),
                "total_cost": str(total_cost),
                "line_count": len(items),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(purchase_order.id, store_id)

    async def _build_items(
        self,
        store_id: uuid.UUID,
        supplier_id: uuid.UUID,
        payload: PurchaseOrderCreateRequest,
    ) -> list[_ResolvedLine]:
        """Resolve every line's cost server-side and compute its total.

        A per-line `unit_cost` override is allowed (a supplier can quote a new
        price), but it is still the server that multiplies and sums — the
        client's own arithmetic is never trusted.
        """
        seen: set[uuid.UUID] = set()
        resolved: list[_ResolvedLine] = []
        for line in payload.items:
            if line.product_id in seen:
                raise ValidationException(
                    "The same product appears twice; merge the lines",
                    error_code="DUPLICATE_PURCHASE_ORDER_LINE",
                )
            seen.add(line.product_id)

            product = await self._products.get_for_store(line.product_id, store_id)
            if product is None:
                raise ProductNotFoundException(
                    "One or more products are not available in this store",
                    details={"product_id": str(line.product_id)},
                )

            unit_cost = line.unit_cost
            if unit_cost is None:
                link = await self._links.get_pairing(
                    product.id, supplier_id, store_id
                )
                if link is None:
                    raise BusinessRuleException(
                        "No cost price is on file for this product and supplier; "
                        "supply unit_cost or link the product to the supplier",
                        error_code="MISSING_SUPPLIER_COST",
                        details={"product_id": str(product.id)},
                    )
                unit_cost = link.cost_price

            unit_cost = money(unit_cost)
            resolved.append(
                _ResolvedLine(
                    product_id=product.id,
                    quantity_ordered=line.quantity,
                    unit_cost=unit_cost,
                    line_total=money(unit_cost * line.quantity),
                )
            )
        return resolved

    # --- lifecycle ----------------------------------------------------------

    async def send(
        self,
        auth: AuthContext,
        purchase_order_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        """DRAFT -> SENT. Only a DRAFT is editable; SENT and later are immutable
        except through receiving and payment."""
        store_id = auth.require_store_id()
        purchase_order = await self._get_owned(purchase_order_id, store_id)
        if purchase_order.status is not PurchaseOrderStatus.DRAFT:
            raise InvalidStateTransitionException(
                "Only a draft purchase order can be sent",
                error_code="INVALID_PURCHASE_ORDER_TRANSITION",
                details={"from": purchase_order.status.value, "to": "SENT"},
            )

        now = datetime.now(timezone.utc)
        await self._orders.set_status(
            purchase_order.id, store_id, PurchaseOrderStatus.SENT, sent_at=now
        )
        await self._audit.record(
            action=AuditAction.PURCHASE_ORDER_SENT,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            metadata={"po_number": purchase_order.po_number},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(purchase_order.id, store_id)

    async def receive(
        self,
        auth: AuthContext,
        purchase_order_id: uuid.UUID,
        payload: PurchaseOrderReceiveRequest,
        *,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        """Record a delivery: received quantities, stock, ledger, status.

        All in one transaction — a failure anywhere rolls back the whole
        receipt, so stock can never be incremented for a receipt that did not
        fully apply.
        """
        store_id = auth.require_store_id()
        purchase_order = await self._get_owned(purchase_order_id, store_id)
        if purchase_order.status not in _RECEIVABLE_STATUSES:
            raise InvalidStateTransitionException(
                "Only a sent or partially received purchase order can be received",
                error_code="INVALID_PURCHASE_ORDER_TRANSITION",
                details={"from": purchase_order.status.value, "to": "RECEIVED"},
            )

        items_by_id = {item.id: item for item in purchase_order.items}
        seen: set[uuid.UUID] = set()
        received_lines: list[dict] = []

        for line in payload.lines:
            item = items_by_id.get(line.item_id)
            if item is None:
                raise PurchaseOrderNotFoundException(
                    "That line does not belong to this purchase order",
                    error_code="PURCHASE_ORDER_ITEM_NOT_FOUND",
                )
            if line.item_id in seen:
                raise ValidationException(
                    "The same line appears twice; merge the quantities",
                    error_code="DUPLICATE_RECEIVE_LINE",
                )
            seen.add(line.item_id)

            claimed = await self._items.add_received_quantity(
                item.id, store_id, line.quantity_received_now
            )
            if not claimed:
                # Conditional UPDATE refused: this would exceed the ordered
                # quantity. ck_purchase_order_items_received_within_ordered is
                # the final line of defense behind it.
                raise BusinessRuleException(
                    "Receiving that quantity would exceed the quantity ordered",
                    error_code="RECEIVED_EXCEEDS_ORDERED",
                    details={"item_id": str(item.id)},
                )

            await self._inventory.increment_for_receipt(
                store_id=store_id,
                product_id=item.product_id,
                quantity=line.quantity_received_now,
                purchase_order_id=purchase_order.id,
                actor_user_id=auth.user_id,
            )
            received_lines.append(
                {
                    "item_id": str(item.id),
                    "product_id": str(item.product_id),
                    "quantity": str(line.quantity_received_now),
                }
            )

        new_status = await self._recompute_receipt_status(purchase_order, store_id)
        await self._audit.record(
            action=AuditAction.PURCHASE_ORDER_RECEIVED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            metadata={
                "po_number": purchase_order.po_number,
                "lines": received_lines,
                "new_status": new_status.value,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(purchase_order.id, store_id)

    async def _recompute_receipt_status(
        self, purchase_order: PurchaseOrder, store_id: uuid.UUID
    ) -> PurchaseOrderStatus:
        """Fully received -> RECEIVED (+ received_at); otherwise PARTIALLY_RECEIVED."""
        rows = await self._items.list_for_purchase_order(purchase_order.id, store_id)
        fully_received = all(
            Decimal(row.quantity_received) >= Decimal(row.quantity_ordered)
            for row in rows
        )
        if fully_received:
            await self._orders.set_status(
                purchase_order.id,
                store_id,
                PurchaseOrderStatus.RECEIVED,
                received_at=datetime.now(timezone.utc),
            )
            return PurchaseOrderStatus.RECEIVED
        await self._orders.set_status(
            purchase_order.id, store_id, PurchaseOrderStatus.PARTIALLY_RECEIVED
        )
        return PurchaseOrderStatus.PARTIALLY_RECEIVED

    async def record_payment(
        self,
        auth: AuthContext,
        purchase_order_id: uuid.UUID,
        amount: Decimal,
        *,
        method: str | None = None,
        notes: str | None = None,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        """Insert a payment row and claim the headroom atomically."""
        store_id = auth.require_store_id()
        purchase_order = await self._get_owned(purchase_order_id, store_id)
        if purchase_order.status is PurchaseOrderStatus.CANCELLED:
            raise BusinessRuleException(
                "A cancelled purchase order cannot take a payment",
                error_code="PURCHASE_ORDER_CANCELLED",
            )

        payment_amount = money(amount)
        if payment_amount <= _ZERO:
            raise ValidationException(
                "A payment must be greater than zero",
                error_code="INVALID_PAYMENT_AMOUNT",
            )

        # Read before the UPDATE: a refused conditional update expires the
        # attribute, and reading it afterwards would be a lazy load outside the
        # async context.
        remaining_before = Decimal(purchase_order.remaining_amount)

        claimed = await self._orders.add_payment_amount(
            purchase_order.id, store_id, payment_amount
        )
        if not claimed:
            # Single conditional UPDATE refused: this would overpay.
            # ck_purchase_orders_paid_within_total backs it up.
            raise ConflictException(
                "That payment would exceed the amount still owed",
                error_code="PAYMENT_EXCEEDS_REMAINING",
                details={"remaining_amount": str(remaining_before)},
            )

        self._payments.record(
            purchase_order_id=purchase_order.id,
            amount=payment_amount,
            method=method,
            recorded_by_user_id=auth.user_id,
            notes=notes,
        )
        await self._session.flush()
        await self._session.refresh(purchase_order)
        payment_status = self._derive_payment_status(
            total_cost=Decimal(purchase_order.total_cost),
            amount_paid=Decimal(purchase_order.amount_paid),
            due_date=purchase_order.due_date,
        )
        await self._orders.set_payment_status(
            purchase_order.id, store_id, payment_status
        )

        await self._audit.record(
            action=AuditAction.PURCHASE_ORDER_PAYMENT_RECORDED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            metadata={
                "po_number": purchase_order.po_number,
                "amount": str(payment_amount),
                "amount_paid": str(purchase_order.amount_paid),
                "payment_status": payment_status.value,
                "method": (method or "")[:32],
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(purchase_order.id, store_id)

    async def cancel(
        self,
        auth: AuthContext,
        purchase_order_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        """Only DRAFT/SENT can be cancelled outright.

        A PARTIALLY_RECEIVED PO holds stock that physically arrived, so
        cancelling it would leave stock unexplained; it must be received (or
        its remaining lines zeroed) first.
        """
        store_id = auth.require_store_id()
        purchase_order = await self._get_owned(purchase_order_id, store_id)
        if purchase_order.status not in _CANCELLABLE_STATUSES:
            raise InvalidStateTransitionException(
                "Only a draft or sent purchase order can be cancelled",
                error_code="INVALID_PURCHASE_ORDER_TRANSITION",
                details={"from": purchase_order.status.value, "to": "CANCELLED"},
            )

        await self._orders.set_status(
            purchase_order.id, store_id, PurchaseOrderStatus.CANCELLED
        )
        await self._audit.record(
            action=AuditAction.PURCHASE_ORDER_CANCELLED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            metadata={"po_number": purchase_order.po_number},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(purchase_order.id, store_id)

    # --- reads --------------------------------------------------------------

    async def get(
        self, auth: AuthContext, purchase_order_id: uuid.UUID
    ) -> PurchaseOrder:
        return await self._get_owned(purchase_order_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: PurchaseOrderStatus | None = None,
        payment_status: PurchaseOrderPaymentStatus | None = None,
        supplier_id: uuid.UUID | None = None,
    ) -> tuple[Sequence[PurchaseOrder], int]:
        store_id = auth.require_store_id()
        rows = await self._orders.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            status=status,
            payment_status=payment_status,
            supplier_id=supplier_id,
        )
        total = await self._orders.count_for_store(
            store_id,
            status=status,
            payment_status=payment_status,
            supplier_id=supplier_id,
        )
        return rows, total

    async def list_payments(
        self, auth: AuthContext, purchase_order_id: uuid.UUID
    ) -> Sequence[PurchaseOrderPayment]:
        store_id = auth.require_store_id()
        purchase_order = await self._get_owned(purchase_order_id, store_id)
        return await self._payments.list_for_purchase_order(
            purchase_order.id, store_id
        )

    # --- internals ----------------------------------------------------------

    @staticmethod
    def _derive_payment_status(
        *, total_cost: Decimal, amount_paid: Decimal, due_date: date | None
    ) -> PurchaseOrderPaymentStatus:
        """OVERDUE is derived, not stored independently: it means "still owes
        money past the due date", so it outranks UNPAID/PARTIALLY_PAID."""
        if amount_paid >= total_cost and total_cost > _ZERO:
            return PurchaseOrderPaymentStatus.PAID
        if due_date is not None and due_date < datetime.now(timezone.utc).date():
            return PurchaseOrderPaymentStatus.OVERDUE
        if amount_paid > _ZERO:
            return PurchaseOrderPaymentStatus.PARTIALLY_PAID
        return PurchaseOrderPaymentStatus.UNPAID

    async def _get_owned(
        self, purchase_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> PurchaseOrder:
        purchase_order = await self._orders.get_for_store(purchase_order_id, store_id)
        if purchase_order is None:
            # 404 rather than 403: confirming existence would be an enumeration
            # oracle (ARCHITECTURE.md section 3).
            raise PurchaseOrderNotFoundException()
        return purchase_order


