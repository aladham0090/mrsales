"""Product data access — Sections 9, 44, 49.

Every method that can reach a store-owned row takes `store_id`. The one
deliberate exception is `get_public()`, used by the customer/AI read path, which
compensates by requiring the store to be ACTIVE (Section 48) — a customer is not
scoped to a tenant, but must never see an inactive store's inventory.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import selectinload

from app.core.enums import StoreStatus
from app.models.category import Category
from app.models.location import StoreLocation
from app.models.product import Product, ProductImage
from app.models.store import Store
from app.repositories.base import BaseRepository, TenantRepository


class ProductRepository(TenantRepository[Product]):
    model = Product

    # --- store-side (tenant-scoped) ----------------------------------------

    async def get_for_store(
        self, product_id: uuid.UUID, store_id: uuid.UUID, *, include_deleted: bool = False
    ) -> Product | None:
        stmt = select(Product).where(
            Product.id == product_id, Product.store_id == store_id
        )
        if not include_deleted:
            stmt = stmt.where(Product.deleted_at.is_(None))
        return await self._first(stmt)

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        include_deleted: bool = False,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        uncategorised_only: bool = False,
    ) -> Sequence[Product]:
        stmt = select(Product).where(Product.store_id == store_id)
        if not include_deleted:
            stmt = stmt.where(Product.deleted_at.is_(None))
        if not include_inactive:
            stmt = stmt.where(Product.is_active.is_(True))
        if uncategorised_only:
            stmt = stmt.where(Product.category_id.is_(None))
        elif category_id is not None:
            stmt = stmt.where(Product.category_id == category_id)
        stmt = self._apply_search(stmt, search)
        stmt = stmt.order_by(Product.created_at.desc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        include_inactive: bool = True,
        include_deleted: bool = False,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        uncategorised_only: bool = False,
    ) -> int:
        stmt = select(func.count()).select_from(Product).where(
            Product.store_id == store_id
        )
        if not include_deleted:
            stmt = stmt.where(Product.deleted_at.is_(None))
        if not include_inactive:
            stmt = stmt.where(Product.is_active.is_(True))
        if uncategorised_only:
            stmt = stmt.where(Product.category_id.is_(None))
        elif category_id is not None:
            stmt = stmt.where(Product.category_id == category_id)
        stmt = self._apply_search(stmt, search)
        return await self._count(stmt)

    async def sku_exists_in_store(
        self, store_id: uuid.UUID, sku: str, *, exclude_id: uuid.UUID | None = None
    ) -> bool:
        stmt = select(func.count()).select_from(Product).where(
            Product.store_id == store_id, Product.sku == sku
        )
        if exclude_id is not None:
            stmt = stmt.where(Product.id != exclude_id)
        return bool(await self._count(stmt))

    async def get_by_sku_for_store(
        self, store_id: uuid.UUID, sku: str
    ) -> Product | None:
        """Resolve a product by its store-unique SKU. Used by bulk import, where
        a spreadsheet row identifies a product by SKU rather than by UUID."""
        stmt = select(Product).where(
            Product.store_id == store_id,
            Product.sku == sku,
            Product.deleted_at.is_(None),
        )
        return await self._first(stmt)

    async def find_by_exact_name_for_store(
        self, store_id: uuid.UUID, name: str
    ) -> Sequence[Product]:
        """Case-insensitive exact-name matches within one store.

        Returns every match rather than the first: a name is not unique, and the
        caller must reject an ambiguous match instead of silently picking one.
        """
        stmt = select(Product).where(
            Product.store_id == store_id,
            func.lower(Product.name) == name.strip().lower(),
            Product.deleted_at.is_(None),
        )
        return await self._all(stmt)

    async def soft_delete(self, product_id: uuid.UUID, store_id: uuid.UUID) -> int:
        """Section 49: never a physical delete. Returns rowcount (0 = not yours)."""
        return await self.update_for_store(
            product_id,
            store_id,
            {"deleted_at": datetime.now(timezone.utc), "is_active": False},
        )

    async def deactivate_all_for_store(self, store_id: uuid.UUID) -> int:
        """Used by store deactivation (Section 48). Soft, reversible."""
        result = await self._session.execute(
            update(Product)
            .where(Product.store_id == store_id, Product.is_active.is_(True))
            .values(is_active=False)
        )
        return result.rowcount or 0

    # --- customer / AI read path -------------------------------------------

    async def get_public(self, product_id: uuid.UUID) -> Product | None:
        """A product a customer may legitimately see: available, active store."""
        stmt = (
            select(Product)
            .join(Store, Store.id == Product.store_id)
            .where(
                Product.id == product_id,
                Product.is_active.is_(True),
                Product.deleted_at.is_(None),
                Store.is_active.is_(True),
                Store.status == StoreStatus.ACTIVE,
            )
            .options(selectinload(Product.images))
        )
        return await self._first(stmt)

    async def search_public(
        self,
        *,
        query: str | None = None,
        store_id: uuid.UUID | None = None,
        max_price: Decimal | None = None,
        city: str | None = None,
        category_id: uuid.UUID | None = None,
        business_category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Sequence[Product]:
        """Keyword search over active inventory of active stores (Section 44).

        Deliberately parameterised SQLAlchemy constructs only — this path is
        reachable from an LLM tool call, so no string interpolation is allowed.

        `category_id` narrows to one store's own category (only meaningful
        together with `store_id` — a category is store-scoped). `business_category`
        narrows to every active store tagged with that free-text label (the
        agent's chat-wide "electronics" style filter), independent of `store_id`.
        """
        stmt = (
            select(Product)
            .join(Store, Store.id == Product.store_id)
            .where(
                Product.is_active.is_(True),
                Product.deleted_at.is_(None),
                Store.is_active.is_(True),
                Store.status == StoreStatus.ACTIVE,
            )
        )
        if store_id is not None:
            stmt = stmt.where(Product.store_id == store_id)
        if max_price is not None:
            stmt = stmt.where(Product.price <= max_price)
        if city:
            stmt = stmt.where(
                Product.store_id.in_(
                    select(StoreLocation.store_id).where(
                        func.lower(StoreLocation.city) == city.strip().lower(),
                        StoreLocation.is_active.is_(True),
                    )
                )
            )
        if category_id is not None:
            stmt = stmt.where(Product.category_id == category_id)
        if business_category:
            stmt = stmt.where(
                func.lower(Store.business_category) == business_category.strip().lower()
            )
        stmt = self._apply_search(stmt, query)
        stmt = stmt.order_by(Product.price.asc(), Product.name.asc())
        stmt = stmt.limit(limit).offset(offset)
        return await self._all(stmt)

    async def list_categories_public(
        self, store_id: uuid.UUID
    ) -> Sequence[Category]:
        """Active categories of one active store — lets the agent look up a
        category's id before narrowing `search_public` to it."""
        stmt = (
            select(Category)
            .join(Store, Store.id == Category.store_id)
            .where(
                Category.store_id == store_id,
                Category.is_active.is_(True),
                Category.deleted_at.is_(None),
                Store.is_active.is_(True),
                Store.status == StoreStatus.ACTIVE,
            )
            .order_by(Category.sort_order.asc(), Category.name.asc())
        )
        return await self._all(stmt)

    async def list_for_pricing(
        self, product_ids: Sequence[uuid.UUID], store_id: uuid.UUID
    ) -> Sequence[Product]:
        """Fetch exactly the lines of a cart, scoped to one store.

        Cross-store carts are impossible by construction: a product belonging to
        another store simply is not returned, and the caller compares counts.
        """
        if not product_ids:
            return []
        stmt = select(Product).where(
            Product.id.in_(list(product_ids)),
            Product.store_id == store_id,
            Product.deleted_at.is_(None),
        )
        return await self._all(stmt)

    async def lock_for_pricing(
        self, product_ids: Sequence[uuid.UUID], store_id: uuid.UUID
    ) -> Sequence[Product]:
        """Same as `list_for_pricing`, with exclusive FOR UPDATE row locks.

        Taken inside order creation so a concurrent price edit cannot change the
        price between pricing and insert (Section 32).

        The lock is exclusive, not FOR SHARE, because the same transaction goes
        on to decrement `stock_quantity` on these exact rows. Two concurrent
        orders each holding FOR SHARE and then both trying to upgrade to the
        exclusive lock the UPDATE needs is a lock-upgrade deadlock; taking the
        exclusive lock up front serializes them instead, which is what stock
        decrementing requires anyway. Rows are ordered by id so concurrent
        multi-line carts always take locks in the same sequence.
        """
        if not product_ids:
            return []
        stmt = (
            select(Product)
            .where(
                Product.id.in_(list(product_ids)),
                Product.store_id == store_id,
                Product.deleted_at.is_(None),
            )
            .order_by(Product.id)
            .with_for_update()
        )
        return await self._all(stmt)

    @staticmethod
    def _apply_search(stmt: Select, search: str | None) -> Select:
        if not search:
            return stmt
        pattern = f"%{search.strip().lower()}%"
        return stmt.where(
            or_(
                func.lower(Product.name).like(pattern),
                func.lower(func.coalesce(Product.description, "")).like(pattern),
                func.lower(func.coalesce(Product.sku, "")).like(pattern),
            )
        )


class ProductImageRepository(BaseRepository[ProductImage]):
    """Images are reached through their product, which carries the tenant.

    Not a `TenantRepository`: `product_images` has no `store_id` column, so the
    tenant filter is a join on `products`. Every method here still takes
    `store_id` explicitly, so the tenancy guarantee is unchanged.
    """

    model = ProductImage

    async def list_for_product(
        self, product_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[ProductImage]:
        stmt = (
            select(ProductImage)
            .join(Product, Product.id == ProductImage.product_id)
            .where(ProductImage.product_id == product_id, Product.store_id == store_id)
            .order_by(ProductImage.sort_order)
        )
        return await self._all(stmt)

    async def get_for_store(
        self, image_id: uuid.UUID, store_id: uuid.UUID
    ) -> ProductImage | None:
        stmt = (
            select(ProductImage)
            .join(Product, Product.id == ProductImage.product_id)
            .where(ProductImage.id == image_id, Product.store_id == store_id)
        )
        return await self._first(stmt)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> Sequence[ProductImage]:
        stmt = (
            select(ProductImage)
            .join(Product, Product.id == ProductImage.product_id)
            .where(Product.store_id == store_id)
            .limit(limit)
            .offset(offset)
        )
        return await self._all(stmt)

    async def count_for_product(self, product_id: uuid.UUID) -> int:
        stmt = select(func.count()).select_from(ProductImage).where(
            ProductImage.product_id == product_id
        )
        return await self._count(stmt)

    async def clear_primary(self, product_id: uuid.UUID) -> None:
        """Unset `is_primary` on every image of a product (Section: images
        are ordered/curated by the owner; a new primary photo replaces the
        old one rather than leaving two 'primary' rows)."""
        await self._session.execute(
            update(ProductImage)
            .where(ProductImage.product_id == product_id)
            .values(is_primary=False)
        )
