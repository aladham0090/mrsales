"""PricingService — the single source of truth for money (Section 46).

Every subtotal, discount, delivery fee and total in the system is produced here.
Nothing else in the codebase is allowed to contain a pricing formula, and no
client-supplied amount is ever trusted (Section 13 / 16).

Discount selection follows ARCHITECTURE.md section 7, which resolves the tension
between Section 9 ("add the discount rate from the discount table") and
Section 12 ("fixed discount cannot create invalid negative prices"): discounts
are selected, never stacked.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import DiscountType
from app.core.exceptions import (
    BusinessRuleException,
    ProductNotFoundException,
    StoreInactiveException,
    StoreNotFoundException,
    ValidationException,
)
from app.models.discount import Discount, SessionDiscountStep
from app.models.product import Product
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.discount_repository import (
    DiscountRepository,
    SessionDiscountStepRepository,
)
from app.repositories.product_repository import ProductRepository
from app.repositories.store_repository import StoreRepository
from app.schemas.pricing import CartLineInput, PriceQuote, PricedLine

_MONEY = Decimal("0.01")
_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")


def money(value: Decimal) -> Decimal:
    """Round half-up to 2 decimals. The only rounding rule in the system."""
    return Decimal(value).quantize(_MONEY, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class _DiscountChoice:
    """A candidate discount for one line, with its computed money benefit."""

    amount: Decimal
    discount: Discount | None
    ladder_step: int | None = None


@dataclass(frozen=True, slots=True)
class _DeliveryOutcome:
    fee: Decimal
    available: bool
    free_threshold: Decimal | None
    estimated_minutes: int | None


class PricingService:
    """Computes authoritative prices. Reads only; never mutates and never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._products = ProductRepository(session)
        self._discounts = DiscountRepository(session)
        self._ladder_steps = SessionDiscountStepRepository(session)
        self._delivery = DeliveryRepository(session)
        self._stores = StoreRepository(session)

    # --- public API ---------------------------------------------------------

    async def quote_cart(
        self,
        *,
        store_id: uuid.UUID,
        items: Sequence[CartLineInput],
        delivery_requested: bool = False,
        session_id: uuid.UUID | None = None,
        require_active_store: bool = True,
        lock_products: bool = False,
        now: datetime | None = None,
    ) -> PriceQuote:
        """Price a cart.

        `lock_products=True` takes FOR SHARE row locks so a concurrent price edit
        cannot slip between pricing and order insert (used by OrderService).
        """
        reference = now or datetime.now(timezone.utc)
        self._validate_items(items)

        store = await self._stores.get(store_id)
        if store is None:
            raise StoreNotFoundException()
        if require_active_store and not store.can_transact:
            raise StoreInactiveException()

        products = await self._load_products(
            store_id, [item.product_id for item in items], lock=lock_products
        )
        currency = self._resolve_currency(products.values())

        candidate_discounts = await self._discounts.list_applicable(
            store_id, list(products.keys()), now=reference
        )
        ladder_by_product = await self._load_ladder_steps(session_id)

        lines: list[PricedLine] = []
        for item in items:
            product = products[item.product_id]
            lines.append(
                self._price_line(
                    product=product,
                    quantity=item.quantity,
                    candidates=candidate_discounts,
                    ladder=ladder_by_product.get(product.id),
                )
            )

        subtotal = money(sum((line.line_gross for line in lines), _ZERO))
        discount_total = money(sum((line.discount_amount for line in lines), _ZERO))
        delivery = await self._compute_delivery(
            store_id=store_id,
            net_amount=subtotal - discount_total,
            requested=delivery_requested,
        )
        total = money(subtotal - discount_total + delivery.fee)

        return PriceQuote(
            store_id=store_id,
            currency=currency,
            subtotal=subtotal,
            discount_total=discount_total,
            delivery_fee=delivery.fee,
            total=total,
            delivery_requested=delivery_requested,
            delivery_available=delivery.available,
            free_delivery_threshold=delivery.free_threshold,
            estimated_delivery_minutes=delivery.estimated_minutes,
            lines=lines,
        )

    async def preview_best_discount(
        self, product: Product, *, now: datetime | None = None
    ) -> tuple[Decimal, Decimal] | None:
        """Best discount for one unit of `product`, for *display only* (e.g.
        the chat product cards) - never for checkout, which always goes
        through `quote_cart` so client and server can't drift.

        No ladder/session applies here (Section 7 step 4's negotiated
        override only exists within a chat session's cart flow), so this is
        exactly the store-wide/product-specific base-discount selection,
        applied to a single unit. Returns `None` when nothing applies.
        """
        reference = now or datetime.now(timezone.utc)
        candidates = await self._discounts.list_applicable(
            product.store_id, [product.id], now=reference
        )
        unit_price = money(product.price)
        choice = self._select_base_discount(product, candidates, unit_price)
        if choice.discount is None or choice.amount <= _ZERO:
            return None
        discounted_price = money(unit_price - choice.amount)
        return unit_price, discounted_price

    def ladder_step_value(self, discount: Discount, step_index: int) -> Decimal:
        """The store-configured value at a ladder index.

        The only path by which a ladder value reaches the rest of the system —
        an LLM can never supply one (Section 12 / 24).
        """
        steps = discount.steps or []
        if step_index < 0 or step_index >= len(steps):
            raise BusinessRuleException(
                "Requested discount step does not exist",
                error_code="DISCOUNT_STEP_OUT_OF_RANGE",
            )
        try:
            return Decimal(str(steps[step_index]))
        except (ArithmeticError, ValueError) as exc:
            raise BusinessRuleException(
                "Discount ladder is misconfigured",
                error_code="DISCOUNT_LADDER_INVALID",
            ) from exc

    # --- line pricing -------------------------------------------------------

    def _price_line(
        self,
        *,
        product: Product,
        quantity: int,
        candidates: Sequence[Discount],
        ladder: SessionDiscountStep | None,
    ) -> PricedLine:
        unit_price = money(product.price)
        line_gross = money(unit_price * quantity)

        base = self._select_base_discount(product, candidates, line_gross)
        chosen = self._apply_ladder_override(base, ladder, candidates, line_gross)

        discount_amount = min(money(chosen.amount), line_gross)
        if discount_amount < _ZERO:
            discount_amount = _ZERO

        return PricedLine(
            product_id=product.id,
            product_name=product.name,
            unit_price=unit_price,
            quantity=quantity,
            line_gross=line_gross,
            discount_amount=discount_amount,
            line_total=money(line_gross - discount_amount),
            discount_id=chosen.discount.id if chosen.discount else None,
            discount_name=chosen.discount.name if chosen.discount else None,
            ladder_step=chosen.ladder_step,
        )

    def _select_base_discount(
        self,
        product: Product,
        candidates: Sequence[Discount],
        line_gross: Decimal,
    ) -> _DiscountChoice:
        """Deterministic single-discount selection (ARCHITECTURE.md section 7).

        Product-specific always beats store-wide; within a tier the larger money
        benefit wins; ties break by earliest start_at then id, so the result is
        reproducible.
        """
        best = _DiscountChoice(amount=_ZERO, discount=None)
        best_specific = False

        for discount in candidates:
            if discount.product_id is not None and discount.product_id != product.id:
                continue
            amount = self._discount_amount(discount.discount_type, discount.discount_value, line_gross)
            if amount <= _ZERO:
                continue
            is_specific = discount.product_id is not None

            if best.discount is None:
                best, best_specific = _DiscountChoice(amount, discount), is_specific
                continue
            if is_specific != best_specific:
                # Specificity dominates magnitude.
                if is_specific:
                    best, best_specific = _DiscountChoice(amount, discount), is_specific
                continue
            if self._prefers(amount, discount, best.amount, best.discount):
                best = _DiscountChoice(amount, discount)

        return best

    def _apply_ladder_override(
        self,
        base: _DiscountChoice,
        ladder: SessionDiscountStep | None,
        candidates: Sequence[Discount],
        line_gross: Decimal,
    ) -> _DiscountChoice:
        """A negotiated step replaces the base discount only if it is better.

        A customer never loses a standing discount by negotiating
        (ARCHITECTURE.md section 7 step 4).
        """
        if ladder is None:
            return base
        ladder_discount = next(
            (d for d in candidates if d.id == ladder.discount_id), None
        )
        if ladder_discount is None or not ladder_discount.has_ladder:
            return base

        step_value = self.ladder_step_value(ladder_discount, ladder.current_step)
        amount = self._discount_amount(
            ladder_discount.discount_type, step_value, line_gross
        )
        if amount <= base.amount:
            return base
        return _DiscountChoice(amount, ladder_discount, ladder.current_step)

    def _discount_amount(
        self, discount_type: DiscountType, value: Decimal, line_gross: Decimal
    ) -> Decimal:
        """Convert a discount definition into money for one line."""
        if value is None or value <= _ZERO:
            return _ZERO
        if discount_type is DiscountType.PERCENTAGE:
            capped = min(Decimal(value), settings.max_discount_percentage, _HUNDRED)
            return money(line_gross * capped / _HUNDRED)
        # FIXED_AMOUNT: clamped to the line so a price can never go negative.
        return min(money(Decimal(value)), line_gross)

    @staticmethod
    def _prefers(
        amount: Decimal,
        discount: Discount,
        best_amount: Decimal,
        best_discount: Discount | None,
    ) -> bool:
        if best_discount is None:
            return True
        if amount != best_amount:
            return amount > best_amount
        if discount.start_at != best_discount.start_at:
            return discount.start_at < best_discount.start_at
        return str(discount.id) < str(best_discount.id)

    # --- delivery -----------------------------------------------------------

    async def _compute_delivery(
        self, *, store_id: uuid.UUID, net_amount: Decimal, requested: bool
    ) -> _DeliveryOutcome:
        """Delivery fee is always server-computed (Section 13).

        `minimum_order_amount` is the threshold at/above which delivery is free
        (ARCHITECTURE.md section 7).
        """
        config = await self._delivery.get_by_store(store_id)
        if config is None or not config.enabled:
            return _DeliveryOutcome(_ZERO, False, None, None)
        if not requested:
            return _DeliveryOutcome(
                _ZERO, True, config.minimum_order_amount, config.estimated_delivery_minutes
            )
        fee = money(config.delivery_fee)
        threshold = config.minimum_order_amount
        if threshold is not None and net_amount >= money(threshold):
            fee = _ZERO
        return _DeliveryOutcome(
            fee, True, threshold, config.estimated_delivery_minutes
        )

    # --- loading / validation ----------------------------------------------

    def _validate_items(self, items: Sequence[CartLineInput]) -> None:
        if not items:
            raise ValidationException(
                "A cart must contain at least one item", error_code="EMPTY_CART"
            )
        seen: set[uuid.UUID] = set()
        for item in items:
            if item.quantity <= 0:
                raise ValidationException(
                    "Quantity must be greater than zero",
                    error_code="INVALID_QUANTITY",
                )
            if item.product_id in seen:
                raise ValidationException(
                    "The same product appears twice in the cart; merge the lines",
                    error_code="DUPLICATE_CART_LINE",
                )
            seen.add(item.product_id)

    async def _load_products(
        self, store_id: uuid.UUID, product_ids: Sequence[uuid.UUID], *, lock: bool
    ) -> dict[uuid.UUID, Product]:
        fetch = self._products.lock_for_pricing if lock else self._products.list_for_pricing
        rows = await fetch(product_ids, store_id)
        by_id = {product.id: product for product in rows}
        missing = [pid for pid in product_ids if pid not in by_id]
        if missing:
            # Also the cross-store case: another store's product is simply absent.
            raise ProductNotFoundException(
                "One or more products are not available in this store",
                details={"product_ids": [str(pid) for pid in missing]},
            )
        unavailable = [p.id for p in by_id.values() if not p.is_available]
        if unavailable:
            raise BusinessRuleException(
                "One or more products are no longer available",
                error_code="PRODUCT_UNAVAILABLE",
                details={"product_ids": [str(pid) for pid in unavailable]},
            )
        return by_id

    async def _load_ladder_steps(
        self, session_id: uuid.UUID | None
    ) -> dict[uuid.UUID, SessionDiscountStep]:
        if session_id is None:
            return {}
        rows = await self._ladder_steps.list_for_session(session_id)
        return {row.product_id: row for row in rows}

    def _resolve_currency(self, products: Sequence[Product]) -> str:
        currencies = {product.currency for product in products}
        if len(currencies) > 1:
            raise BusinessRuleException(
                "A cart cannot mix currencies",
                error_code="MIXED_CURRENCY_CART",
            )
        return currencies.pop() if currencies else settings.default_currency
