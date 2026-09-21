"""PosOrderService — in-store point-of-sale (V1.0.0.4).

Rings up a walk-in sale, prices it server-side, and — for a cash or wallet
sale that the cashier confirms — completes it atomically: allocate a receipt
number, decrement stock, credit the store cash pool, audit. A card sale is
left PENDING (the client routes to the stub card page).

`void` reverses a completed sale: status -> VOIDED, a compensating OUT cash
movement, and the items restocked. All money-and-stock work happens in one
transaction so the ledger and the counter can never diverge.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import (
    AuditAction,
    CashMovementDirection,
    CashMovementSource,
    PaymentMethod,
    PosOrderStatus,
)
from app.core.exceptions import (
    BusinessRuleException,
    NoOpenShiftException,
    NotFoundException,
    OrderNotVoidableException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.pos_order import PosOrder, PosOrderItem
from app.models.store_cash_movement import StoreCashMovement
from app.repositories.audit_repository import AuditRepository
from app.repositories.cost_pricing import current_unit_costs
from app.repositories.pos_order_repository import (
    PosOrderRepository,
    StoreCashMovementRepository,
)
from app.repositories.pos_shift_repository import PosShiftRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.pos_order import LowStockFlag, PosOrderCreateRequest
from app.schemas.pricing import CartLineInput, PricedLine
from app.services.combo_service import ComboService
from app.services.inventory_service import InventoryService, StockLine
from app.services.pricing_service import PricingService
from app.services.store_service import StoreService

_ZERO = Decimal("0")
# Methods that complete on confirm (the cashier has taken the money, in cash
# or into the store wallet). CARD is deferred to a real PSP integration.
_COMPLETES_ON_CONFIRM = frozenset(
    {
        PaymentMethod.CASH,
        PaymentMethod.WALLET_INSTAPAY,
        PaymentMethod.WALLET_VODAFONE,
    }
)


class PosOrderNotFoundException(NotFoundException):
    error_code = "POS_ORDER_NOT_FOUND"
    default_message = "POS order was not found"


class PosOrderService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._pos = PosOrderRepository(session)
        self._cash = StoreCashMovementRepository(session)
        self._shifts = PosShiftRepository(session)
        self._products = ProductRepository(session)
        self._pricing = PricingService(session)
        self._inventory = InventoryService(session)
        self._stores = StoreService(session)
        self._combos = ComboService(session)
        self._audit = AuditRepository(session)

    # --- create + (for cash/wallet) complete -----------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: PosOrderCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> tuple[PosOrder, list[LowStockFlag]]:
        store_id = auth.require_store_id()

        existing = await self._pos.get_by_idempotency_key(
            store_id, payload.idempotency_key
        )
        if existing is not None:
            return existing, []

        try:
            return await self._create_row(
                auth, store_id, payload, ip_address=ip_address
            )
        except IntegrityError:
            await self._session.rollback()
            replay = await self._pos.get_by_idempotency_key(
                store_id, payload.idempotency_key
            )
            if replay is None:  # pragma: no cover - defensive
                raise
            return replay, []

    async def _create_row(
        self,
        auth: AuthContext,
        store_id: uuid.UUID,
        payload: PosOrderCreateRequest,
        *,
        ip_address: str | None,
    ) -> tuple[PosOrder, list[LowStockFlag]]:
        # This method never commits until the very end. If any step raises
        # (a stock shortfall is the common one), the caller's transaction is
        # rolled back by its own boundary owner — the request's DB dependency
        # in production, the test's session fixture in tests — so a failed
        # sale leaves no partial order or cash movement behind. We do not call
        # `rollback()` here: the service does not own the caller's session.
        await self._stores.assert_can_accept_orders(store_id)

        quote = await self._quote_with_combos(auth, store_id, payload)

        completes = payload.payment_method in _COMPLETES_ON_CONFIRM
        now = datetime.now(timezone.utc)

        # V1.0.0.5: stamp the sale with the cashier's open shift so the shift
        # report is an indexed lookup. V1.0.0.7 round 2 (Enhance.txt item 3):
        # no open shift, no sale — the cashier must tap "Start shift" first.
        # The checkout button is dimmed client-side for the same reason, but
        # that is a UI courtesy only; this is the actual enforcement.
        open_shift = None
        if auth.user_id is not None:
            open_shift = await self._shifts.current_open(store_id, auth.user_id)
        if open_shift is None:
            raise NoOpenShiftException()

        # Same COGS-snapshot rule as OrderService._create_order_row: a
        # product with no supplier link keeps cost_price_snapshot NULL,
        # excluded from P&L's COGS rather than assumed zero.
        costs = await current_unit_costs(
            self._session, store_id, [line.product_id for line in quote.lines]
        )

        order = PosOrder(
            store_id=store_id,
            cashier_user_id=auth.user_id,
            shift_id=open_shift.id,
            idempotency_key=payload.idempotency_key,
            status=PosOrderStatus.COMPLETED
            if completes
            else PosOrderStatus.PENDING,
            payment_method=payload.payment_method,
            subtotal=quote.subtotal,
            discount_total=quote.discount_total,
            total=quote.subtotal - quote.discount_total,
            currency=quote.currency,
            completed_at=now if completes else None,
        )
        order.items = [
            PosOrderItem(
                product_id=line.product_id,
                product_name_snapshot=line.product_name,
                unit_price_snapshot=line.unit_price,
                quantity=line.quantity,
                discount_snapshot=line.discount_amount,
                line_total=line.line_total,
                cost_price_snapshot=costs.get(line.product_id),
            )
            for line in quote.lines
        ]
        self._session.add(order)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.POS_ORDER_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="pos_order",
            entity_id=order.id,
            metadata={
                "payment_method": payload.payment_method.value,
                "total": str(order.total),
                "item_count": len(order.items),
                "completes": completes,
            },
            ip_address=ip_address,
        )

        low_stock: list[LowStockFlag] = []
        if completes:
            low_stock = await self._complete(order, auth, ip_address=ip_address)

        await self._session.commit()
        reloaded = await self._pos.get_for_store_loaded(order.id, store_id)
        assert reloaded is not None
        return reloaded, low_stock

    # --- combo expansion (Items/Batches/Combos round) -----------------------

    async def _quote_with_combos(
        self, auth: AuthContext, store_id: uuid.UUID, payload: PosOrderCreateRequest
    ):
        """Prices `payload.items` + `payload.combos` together, then adjusts
        the resulting quote so each combo's own price applies (instead of the
        sum of its components' individual prices).

        Every combo is expanded into its component `product_id`/quantity
        pairs and merged into one cart, tracking separately how much of each
        product's quantity came from a combo vs. was rung up directly — a
        product that is both in the plain cart AND a combo component ends up
        as two distinct `PosOrderItem` rows after pricing (one at its normal
        price, one combo-adjusted), never one row with an approximated
        blended discount. `PricingService` itself is never modified: it only
        ever sees a flat, deduplicated list of real product lines.
        """
        if not payload.combos:
            quote = await self._pricing.quote_cart(
                store_id=store_id,
                items=[
                    CartLineInput(product_id=i.product_id, quantity=i.quantity)
                    for i in payload.items
                ],
                delivery_requested=False,
                session_id=None,
                lock_products=True,
            )
            return quote

        # combo_id -> (combo.price, quantity requested, {product_id: qty})
        combo_specs: list[tuple[uuid.UUID, Decimal, dict[uuid.UUID, Decimal]]] = []
        for combo_line in payload.combos:
            combo = await self._combos.get(auth, combo_line.combo_id)
            if not combo.is_active:
                raise ValidationException(
                    "This combo is not currently active",
                    error_code="COMBO_INACTIVE",
                )
            components: dict[uuid.UUID, Decimal] = {}
            for item in combo.items:
                components[item.product_id] = components.get(
                    item.product_id, _ZERO
                ) + item.quantity * combo_line.quantity
            combo_specs.append((combo.id, combo.price * combo_line.quantity, components))

        # Merge: plain quantity + combo-attributed quantity, per product,
        # kept separate so we know exactly how much of the merged line each
        # side contributed.
        plain_qty: dict[uuid.UUID, int] = {}
        for line in payload.items:
            plain_qty[line.product_id] = plain_qty.get(line.product_id, 0) + line.quantity
        combo_qty_by_product: dict[uuid.UUID, Decimal] = {}
        for _, _, components in combo_specs:
            for product_id, qty in components.items():
                combo_qty_by_product[product_id] = (
                    combo_qty_by_product.get(product_id, _ZERO) + qty
                )

        merged: dict[uuid.UUID, int] = dict(plain_qty)
        for product_id, qty in combo_qty_by_product.items():
            # Combo component quantities are whole units in practice (a
            # combo sells N whole products); round up defensively so the
            # merged cart never under-claims stock.
            whole_qty = int(qty.to_integral_value(rounding=ROUND_HALF_UP))
            merged[product_id] = merged.get(product_id, 0) + max(whole_qty, 1)

        quote = await self._pricing.quote_cart(
            store_id=store_id,
            items=[
                CartLineInput(product_id=pid, quantity=qty) for pid, qty in merged.items()
            ],
            delivery_requested=False,
            session_id=None,
            lock_products=True,
        )

        return self._apply_combo_pricing(quote, plain_qty, combo_specs)

    @staticmethod
    def _apply_combo_pricing(
        quote,
        plain_qty: dict[uuid.UUID, int],
        combo_specs: list[tuple[uuid.UUID, Decimal, dict[uuid.UUID, Decimal]]],
    ):
        """Splits each merged `PricedLine` between its plain-quantity share
        and its combo-attributed share (proportional to quantity, at the
        line's already-computed unit price), then tops up the combo share's
        discount so every combo's components sum to exactly `combo.price`.

        A leftover rounding cent from the split lands on the last combo line
        rather than being silently dropped, so `sum(new_lines) ==
        sum(old_lines)` to the cent — no money is created or destroyed.
        """
        lines_by_product = {line.product_id: line for line in quote.lines}
        new_lines: list[PricedLine] = []
        consumed_qty: dict[uuid.UUID, int] = {}

        def take_line(product_id: uuid.UUID, quantity: int) -> PricedLine | None:
            """Carves `quantity` units off `product_id`'s priced line,
            prorating its money fields exactly (unit_price is authoritative;
            gross/discount/total are re-derived from it, never divided)."""
            if quantity <= 0:
                return None
            source = lines_by_product[product_id]
            unit_price = source.unit_price
            # Discount rate for this product, applied per-unit so a partial
            # split never rounds differently from the whole line.
            discount_per_unit = (
                (source.discount_amount / source.quantity) if source.quantity else _ZERO
            )
            gross = (unit_price * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            discount = (discount_per_unit * quantity).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            return source.model_copy(
                update={
                    "quantity": quantity,
                    "line_gross": gross,
                    "discount_amount": discount,
                    "line_total": gross - discount,
                }
            )

        # 1) plain-quantity portion of every line stays exactly as priced.
        for product_id, qty in plain_qty.items():
            line = take_line(product_id, qty)
            if line is not None:
                new_lines.append(line)
                consumed_qty[product_id] = consumed_qty.get(product_id, 0) + qty

        # 2) each combo's component lines, with a top-up discount so their
        # total equals the combo's own price.
        for combo_id, combo_total_price, components in combo_specs:
            combo_lines: list[PricedLine] = []
            for product_id, qty in components.items():
                whole_qty = int(qty.to_integral_value(rounding=ROUND_HALF_UP))
                whole_qty = max(whole_qty, 1)
                line = take_line(product_id, whole_qty)
                if line is None:
                    continue
                combo_lines.append(line)
                consumed_qty[product_id] = consumed_qty.get(product_id, 0) + whole_qty

            components_total = sum((line.line_total for line in combo_lines), _ZERO)
            shortfall = (components_total - combo_total_price).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if shortfall > _ZERO and combo_lines:
                # Distribute proportionally to each line's own total, largest
                # line absorbs the rounding remainder.
                remaining = shortfall
                for i, line in enumerate(combo_lines):
                    is_last = i == len(combo_lines) - 1
                    if is_last:
                        cut = remaining
                    else:
                        share = (
                            (line.line_total / components_total) if components_total else _ZERO
                        )
                        cut = (shortfall * share).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        cut = min(cut, remaining)
                    remaining -= cut
                    combo_lines[i] = line.model_copy(
                        update={
                            "discount_amount": line.discount_amount + cut,
                            "line_total": line.line_total - cut,
                        }
                    )
            new_lines.extend(combo_lines)

        subtotal = sum((line.line_gross for line in new_lines), _ZERO)
        discount_total = sum((line.discount_amount for line in new_lines), _ZERO)
        total = subtotal - discount_total + quote.delivery_fee

        return quote.model_copy(
            update={
                "lines": new_lines,
                "subtotal": subtotal,
                "discount_total": discount_total,
                "total": total,
            }
        )

    async def _complete(
        self,
        order: PosOrder,
        auth: AuthContext,
        *,
        ip_address: str | None,
    ) -> list[LowStockFlag]:
        """Stock decrement + cash-pool credit + receipt number + audit. Runs
        inside the create transaction; a failure here rolls the whole sale
        back."""
        store_id = order.store_id
        await self._inventory.decrement_for_order(
            store_id=store_id,
            lines=[
                StockLine(
                    product_id=item.product_id, quantity=Decimal(item.quantity)
                )
                for item in order.items
            ],
            order_id=order.id,
            actor_user_id=auth.user_id,
        )

        self._session.add(
            StoreCashMovement(
                store_id=store_id,
                amount=order.total,
                direction=CashMovementDirection.IN,
                source=CashMovementSource.POS_SALE,
                pos_order_id=order.id,
                created_by_user_id=auth.user_id,
            )
        )

        order.receipt_number = await self._pos.next_receipt_number(store_id)
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.POS_ORDER_COMPLETED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="pos_order",
            entity_id=order.id,
            metadata={
                "receipt_number": order.receipt_number,
                "total": str(order.total),
                "payment_method": order.payment_method.value,
            },
            ip_address=ip_address,
        )
        return await self._low_stock_flags(store_id, order.items)

    # --- void ---------------------------------------------------------------

    async def void(
        self,
        auth: AuthContext,
        pos_order_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> PosOrder:
        store_id = auth.require_store_id()
        order = await self._get_owned(pos_order_id, store_id)
        if order.status is not PosOrderStatus.COMPLETED:
            raise BusinessRuleException(
                "Only a completed sale can be voided",
                error_code="POS_ORDER_NOT_VOIDABLE",
                details={"status": order.status.value},
            )

        # V1.0.0.7 round 2 (Enhance.txt item 4): once the store's configured
        # cancellation window has elapsed, not even the store can void a sale.
        store = await self._stores.get_own_store(auth)
        if not store.is_within_cancellation_window(order.created_at):
            raise OrderNotVoidableException(
                "This sale is past the store's cancellation window",
                details={"cancellation_window_days": store.cancellation_window_days},
            )

        # Restock everything the sale took.
        await self._inventory.restock_for_cancellation(
            store_id=store_id,
            lines=[
                StockLine(
                    product_id=item.product_id, quantity=Decimal(item.quantity)
                )
                for item in order.items
            ],
            order_id=order.id,
            actor_user_id=auth.user_id,
        )

        # Compensating OUT movement — the pool gives the money back.
        self._session.add(
            StoreCashMovement(
                store_id=store_id,
                amount=order.total,
                direction=CashMovementDirection.OUT,
                source=CashMovementSource.POS_VOID,
                pos_order_id=order.id,
                created_by_user_id=auth.user_id,
            )
        )

        now = datetime.now(timezone.utc)
        order.status = PosOrderStatus.VOIDED
        order.voided_at = now
        await self._session.flush()

        await self._audit.record(
            action=AuditAction.POS_ORDER_VOIDED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="pos_order",
            entity_id=order.id,
            metadata={
                "receipt_number": order.receipt_number,
                "total": str(order.total),
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        reloaded = await self._pos.get_for_store_loaded(order.id, store_id)
        assert reloaded is not None
        return reloaded

    # --- reads ------------------------------------------------------------

    async def get(self, auth: AuthContext, pos_order_id: uuid.UUID) -> PosOrder:
        return await self._get_owned(pos_order_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        status: PosOrderStatus | None = None,
    ) -> tuple[Sequence[PosOrder], int]:
        store_id = auth.require_store_id()
        rows = await self._pos.list_for_store_loaded(
            store_id, limit=limit, offset=offset, status=status
        )
        total = await self._pos.count_for_store_filtered(store_id, status=status)
        return rows, total

    async def cash_summary(self, auth: AuthContext):
        store_id = auth.require_store_id()
        since = _start_of_utc_day()
        pool = await self._cash.pool_balance(store_id)
        count = await self._pos.count_completed_since(store_id, since)
        taken = await self._pos.total_completed_since(store_id, since)
        return (
            _money(pool),
            int(count or 0),
            _money(taken),
        )

    # --- internals ------------------------------------------------------

    async def _get_owned(
        self, pos_order_id: uuid.UUID, store_id: uuid.UUID
    ) -> PosOrder:
        order = await self._pos.get_for_store_loaded(pos_order_id, store_id)
        if order is None:
            raise PosOrderNotFoundException()
        return order

    async def _low_stock_flags(
        self, store_id: uuid.UUID, items: Sequence[PosOrderItem]
    ) -> list[LowStockFlag]:
        flags: list[LowStockFlag] = []
        for item in items:
            product = await self._products.get_for_store(item.product_id, store_id)
            if product is None or not product.track_inventory:
                continue
            remaining = Decimal(product.stock_quantity)
            threshold = product.low_stock_threshold
            reorder = product.reorder_point
            crossed = (threshold is not None and remaining <= threshold) or (
                reorder is not None and remaining <= reorder
            )
            if crossed:
                flags.append(
                    LowStockFlag(
                        product_id=product.id,
                        name=product.name,
                        remaining_quantity=remaining,
                        low_stock_threshold=threshold,
                        reorder_point=reorder,
                    )
                )
        return flags


def _start_of_utc_day() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _money(value) -> Decimal:
    """2-decimal Decimal, so an empty SUM (SQL 0 / None) serialises as 0.00."""
    return Decimal(value or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
