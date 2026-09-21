"""ComboService (Items/Batches/Combos round).

`create`/`update` manage the combo header + component lines, verifying every
component belongs to the calling store (same discipline as
`BatchService._resolve_recipe`).

A Combo carries no `stock_quantity` of its own: `available_quantity` is
always derived live as
``min(floor(component.stock_quantity / line.quantity))`` across every
component line — how many combos could be assembled from current stock right
now. `sell()` is the one operation that mutates stock: it deducts each
component individually via the existing `InventoryService`, so a combo sale
is indistinguishable from selling its parts one by one for every reporting
and ledger purpose.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import (
    ComboNotFoundException,
    ComboOutOfStockException,
    ConflictException,
    ProductNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.combo import Combo
from app.repositories.audit_repository import AuditRepository
from app.repositories.combo_repository import ComboRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.combo import ComboCreateRequest, ComboUpdateRequest
from app.services.inventory_service import InventoryService, StockLine

_DUPLICATE_NAME = "A combo with this name already exists in your store"


@dataclass(frozen=True, slots=True)
class PublicComboComponent:
    product_id: uuid.UUID
    product_name: str
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class PublicCombo:
    """A combo as the chat/AI layer may describe it to a customer — real
    component names, not just ids, and the live availability count."""

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    price: Decimal
    currency: str
    available_quantity: Decimal
    components: list[PublicComboComponent] = field(default_factory=list)


class ComboService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._combos = ComboRepository(session)
        self._products = ProductRepository(session)
        self._inventory = InventoryService(session)
        self._audit = AuditRepository(session)

    async def create(
        self,
        auth: AuthContext,
        payload: ComboCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Combo:
        store_id = auth.require_store_id()
        if await self._combos.name_exists_in_store(store_id, payload.name):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_COMBO")

        components = await self._resolve_components(store_id, payload.components)

        combo = Combo(
            store_id=store_id,
            name=payload.name,
            price=payload.price,
            currency=payload.currency,
            is_active=payload.is_active,
        )
        try:
            await self._combos.add_and_flush(combo)
            await self._combos.replace_components(combo.id, components)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                _DUPLICATE_NAME, error_code="DUPLICATE_COMBO"
            ) from exc

        await self._audit.record(
            action=AuditAction.COMBO_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="combo",
            entity_id=combo.id,
            metadata={"name": combo.name, "components": len(components)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(combo.id, store_id)

    async def update(
        self,
        auth: AuthContext,
        combo_id: uuid.UUID,
        payload: ComboUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Combo:
        store_id = auth.require_store_id()
        combo = await self._get_owned(combo_id, store_id)

        values = payload.model_dump(exclude_unset=True, exclude={"components"})
        if payload.components is None and not values:
            raise ValidationException("No fields to update", error_code="EMPTY_UPDATE")

        new_name = values.get("name")
        if new_name and await self._combos.name_exists_in_store(
            store_id, new_name, exclude_id=combo_id
        ):
            raise ConflictException(_DUPLICATE_NAME, error_code="DUPLICATE_COMBO")

        if values:
            await self._combos.update_fields(combo, values)

        component_count = len(combo.items)
        if payload.components is not None:
            components = await self._resolve_components(store_id, payload.components)
            await self._combos.replace_components(combo.id, components)
            component_count = len(components)

        await self._audit.record(
            action=AuditAction.COMBO_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="combo",
            entity_id=combo.id,
            metadata={"fields": sorted(values.keys()), "components": component_count},
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._get_owned(combo.id, store_id)

    async def soft_delete(
        self,
        auth: AuthContext,
        combo_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        store_id = auth.require_store_id()
        await self._get_owned(combo_id, store_id)
        rowcount = await self._combos.soft_delete(combo_id, store_id)
        if rowcount == 0:  # pragma: no cover - defensive
            raise ComboNotFoundException()
        await self._audit.record(
            action=AuditAction.COMBO_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="combo",
            entity_id=combo_id,
            metadata={"soft_delete": True},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, combo_id: uuid.UUID) -> Combo:
        return await self._get_owned(combo_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> tuple[Sequence[Combo], int]:
        store_id = auth.require_store_id()
        rows = await self._combos.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
        )
        total = await self._combos.count_for_store(
            store_id, include_inactive=include_inactive, search=search
        )
        return rows, total

    # --- public read path used by the chat/AI layer (Section 24) -----------

    async def list_active_for_customer(
        self, store_id: uuid.UUID
    ) -> list[PublicCombo]:
        """Combos a customer/agent may be told about, with real component
        names and live availability — never raw ids, never a stale stock
        column. Same trust boundary as `DiscountService.list_active_for_customer`."""
        combos = await self._combos.list_active_public(store_id)
        results: list[PublicCombo] = []
        for combo in combos:
            available = await self.available_quantity(combo)
            components: list[PublicComboComponent] = []
            for line in combo.items:
                product = await self._products.get(line.product_id)
                components.append(
                    PublicComboComponent(
                        product_id=line.product_id,
                        product_name=product.name if product else "Unknown product",
                        quantity=line.quantity,
                    )
                )
            results.append(
                PublicCombo(
                    id=combo.id,
                    store_id=combo.store_id,
                    name=combo.name,
                    price=combo.price,
                    currency=combo.currency,
                    available_quantity=available,
                    components=components,
                )
            )
        return results

    # --- derived availability ------------------------------------------------

    async def available_quantity(self, combo: Combo) -> Decimal:
        """How many of this combo could be assembled from current component
        stock right now. A component with `track_inventory=False` never
        limits availability (mirrors `Product`'s made-to-order escape hatch)."""
        if not combo.items:
            return Decimal("0")

        limits: list[Decimal] = []
        for line in combo.items:
            product = await self._products.get(line.product_id)
            if product is None or not product.track_inventory:
                continue
            limits.append(
                Decimal(math.floor(product.stock_quantity / line.quantity))
            )
        if not limits:
            # Every component is made-to-order: never stock-limited.
            return Decimal("999999")
        return max(min(limits), Decimal("0"))

    # --- selling a combo (deducts components individually) ------------------

    async def sell(
        self,
        *,
        store_id: uuid.UUID,
        combo_id: uuid.UUID,
        quantity: Decimal,
        order_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Deduct `quantity` combos' worth of stock from every component
        product. Runs inside the caller's transaction (does not commit),
        same discipline as `InventoryService.decrement_for_order` — a
        combo sale is just N product decrements sharing one order reference.
        """
        combo = await self._combos.get_for_store(combo_id, store_id)
        if combo is None:
            raise ComboNotFoundException()
        if not combo.is_active:
            raise ComboOutOfStockException(
                "This combo is not currently active", error_code="COMBO_INACTIVE"
            )

        lines = [
            StockLine(product_id=line.product_id, quantity=line.quantity * quantity)
            for line in combo.items
        ]
        await self._inventory.decrement_for_order(
            store_id=store_id,
            lines=lines,
            order_id=order_id,
            actor_user_id=actor_user_id,
        )

    # --- internals ----------------------------------------------------------

    async def _get_owned(self, combo_id: uuid.UUID, store_id: uuid.UUID) -> Combo:
        combo = await self._combos.get_for_store(combo_id, store_id)
        if combo is None:
            raise ComboNotFoundException()
        return combo

    async def _resolve_components(
        self, store_id: uuid.UUID, components
    ) -> list[tuple[uuid.UUID, Decimal]]:
        seen: set[uuid.UUID] = set()
        lines: list[tuple[uuid.UUID, Decimal]] = []
        for line in components:
            if line.product_id in seen:
                raise ValidationException(
                    "The same product appears twice in this combo; merge the "
                    "quantities",
                    error_code="DUPLICATE_COMBO_LINE",
                )
            seen.add(line.product_id)
            product = await self._products.get_for_store(line.product_id, store_id)
            if product is None or not product.is_active:
                raise ProductNotFoundException(
                    "Every combo component must be one of your own active "
                    "products",
                    error_code="COMBO_COMPONENT_INVALID",
                    details={"product_id": str(line.product_id)},
                )
            lines.append((line.product_id, line.quantity))
        return lines
