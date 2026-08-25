"""Supplier data access.

`ProductSupplierRepository` is not a `TenantRepository`: `product_suppliers`
has no `store_id` column, so the tenant filter is a join on `suppliers`. Every
method still takes `store_id` explicitly, so the tenancy guarantee is unchanged
(same shape as `ProductImageRepository`).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, delete, func, or_, select

from app.models.product import Product
from app.models.supplier import ProductSupplier, Supplier
from app.repositories.base import BaseRepository, TenantRepository


class SupplierRepository(TenantRepository[Supplier]):
    model = Supplier

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> Sequence[Supplier]:
        stmt = select(Supplier).where(Supplier.store_id == store_id)
        if not include_inactive:
            stmt = stmt.where(Supplier.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        stmt = stmt.order_by(Supplier.created_at.desc()).limit(limit).offset(offset)
        return await self._all(stmt)

    async def count_for_store(
        self,
        store_id: uuid.UUID,
        *,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> int:
        stmt = select(func.count()).select_from(Supplier).where(
            Supplier.store_id == store_id
        )
        if not include_inactive:
            stmt = stmt.where(Supplier.is_active.is_(True))
        stmt = self._apply_search(stmt, search)
        return await self._count(stmt)

    async def find_by_name(
        self, store_id: uuid.UUID, name: str
    ) -> Supplier | None:
        """Name lookup for the AI path, which resolves a name to an id."""
        stmt = select(Supplier).where(
            Supplier.store_id == store_id,
            func.lower(Supplier.name) == name.strip().lower(),
        )
        return await self._first(stmt)

    async def search_by_name(
        self, store_id: uuid.UUID, name: str, *, limit: int = 5
    ) -> Sequence[Supplier]:
        pattern = f"%{name.strip().lower()}%"
        stmt = (
            select(Supplier)
            .where(
                Supplier.store_id == store_id,
                func.lower(Supplier.name).like(pattern),
            )
            .order_by(Supplier.name)
            .limit(limit)
        )
        return await self._all(stmt)

    @staticmethod
    def _apply_search(stmt: Select, search: str | None) -> Select:
        if not search:
            return stmt
        pattern = f"%{search.strip().lower()}%"
        return stmt.where(
            or_(
                func.lower(Supplier.name).like(pattern),
                func.lower(func.coalesce(Supplier.contact_person, "")).like(pattern),
                func.lower(func.coalesce(Supplier.email, "")).like(pattern),
            )
        )


class ProductSupplierRepository(BaseRepository[ProductSupplier]):
    model = ProductSupplier

    async def get_for_store(
        self, link_id: uuid.UUID, store_id: uuid.UUID
    ) -> ProductSupplier | None:
        stmt = (
            select(ProductSupplier)
            .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
            .where(ProductSupplier.id == link_id, Supplier.store_id == store_id)
        )
        return await self._first(stmt)

    async def get_pairing(
        self, product_id: uuid.UUID, supplier_id: uuid.UUID, store_id: uuid.UUID
    ) -> ProductSupplier | None:
        stmt = (
            select(ProductSupplier)
            .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
            .where(
                ProductSupplier.product_id == product_id,
                ProductSupplier.supplier_id == supplier_id,
                Supplier.store_id == store_id,
            )
        )
        return await self._first(stmt)

    async def list_for_supplier(
        self, supplier_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[ProductSupplier]:
        stmt = (
            select(ProductSupplier)
            .join(Supplier, Supplier.id == ProductSupplier.supplier_id)
            .where(
                ProductSupplier.supplier_id == supplier_id,
                Supplier.store_id == store_id,
            )
            .order_by(ProductSupplier.created_at.desc())
        )
        return await self._all(stmt)

    async def list_for_product(
        self, product_id: uuid.UUID, store_id: uuid.UUID
    ) -> Sequence[ProductSupplier]:
        stmt = (
            select(ProductSupplier)
            .join(Product, Product.id == ProductSupplier.product_id)
            .where(
                ProductSupplier.product_id == product_id, Product.store_id == store_id
            )
            .order_by(ProductSupplier.is_primary.desc(), ProductSupplier.created_at)
        )
        return await self._all(stmt)

    async def clear_primary_for_product(
        self, product_id: uuid.UUID, store_id: uuid.UUID
    ) -> int:
        """Demote any existing primary so at most one survives per product."""
        from sqlalchemy import update

        stmt = (
            update(ProductSupplier)
            .where(
                ProductSupplier.product_id == product_id,
                ProductSupplier.is_primary.is_(True),
                ProductSupplier.supplier_id.in_(
                    select(Supplier.id).where(Supplier.store_id == store_id)
                ),
            )
            .values(is_primary=False)
        )
        result = await self._session.execute(stmt)
        return result.rowcount or 0

    async def delete_pairing(
        self, product_id: uuid.UUID, supplier_id: uuid.UUID, store_id: uuid.UUID
    ) -> int:
        """Unlink. The pairing carries no history, so this is a real delete —
        purchase-order lines snapshot their own cost and never read it back."""
        stmt = delete(ProductSupplier).where(
            ProductSupplier.product_id == product_id,
            ProductSupplier.supplier_id == supplier_id,
            ProductSupplier.supplier_id.in_(
                select(Supplier.id).where(Supplier.store_id == store_id)
            ),
        )
        result = await self._session.execute(stmt)
        return result.rowcount or 0
