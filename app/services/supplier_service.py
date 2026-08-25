"""SupplierService.

Store-scoped CRUD plus the product/supplier link table. Suppliers are store
configuration, so writes sit at the `store:manage` tier; a supplier is
deactivated, never hard-deleted, so purchase-order history keeps resolving.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import (
    ProductNotFoundException,
    SupplierNotFoundException,
)
from app.core.security import AuthContext
from app.models.supplier import ProductSupplier, Supplier
from app.repositories.audit_repository import AuditRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.supplier_repository import (
    ProductSupplierRepository,
    SupplierRepository,
)
from app.schemas.supplier import (
    ProductSupplierLinkRequest,
    SupplierCreateRequest,
    SupplierUpdateRequest,
)


class SupplierService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._suppliers = SupplierRepository(session)
        self._links = ProductSupplierRepository(session)
        self._products = ProductRepository(session)
        self._audit = AuditRepository(session)

    # --- CRUD ---------------------------------------------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: SupplierCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Supplier:
        store_id = auth.require_store_id()
        supplier = Supplier(
            store_id=store_id,
            name=payload.name,
            contact_person=payload.contact_person,
            phone=payload.phone,
            email=payload.email,
            address=payload.address,
            payment_terms_days=payload.payment_terms_days,
            notes=payload.notes,
            is_active=payload.is_active,
        )
        await self._suppliers.add_and_flush(supplier)
        await self._audit.record(
            action=AuditAction.SUPPLIER_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="supplier",
            entity_id=supplier.id,
            metadata={"name": supplier.name},
            ip_address=ip_address,
        )
        await self._session.commit()
        return supplier

    async def update(
        self,
        auth: AuthContext,
        supplier_id: uuid.UUID,
        payload: SupplierUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Supplier:
        store_id = auth.require_store_id()
        supplier = await self._get_owned(supplier_id, store_id)

        values = payload.model_dump(exclude_unset=True)
        if values:
            await self._suppliers.update_fields(supplier, values)
        await self._audit.record(
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="supplier",
            entity_id=supplier.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return supplier

    async def deactivate(
        self,
        auth: AuthContext,
        supplier_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> Supplier:
        """Deactivation, not deletion: purchase orders reference this row."""
        store_id = auth.require_store_id()
        supplier = await self._get_owned(supplier_id, store_id)
        await self._suppliers.update_fields(supplier, {"is_active": False})
        await self._audit.record(
            action=AuditAction.SUPPLIER_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="supplier",
            entity_id=supplier.id,
            metadata={"is_active": False},
            ip_address=ip_address,
        )
        await self._session.commit()
        return supplier

    async def get(self, auth: AuthContext, supplier_id: uuid.UUID) -> Supplier:
        return await self._get_owned(supplier_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
    ) -> tuple[Sequence[Supplier], int]:
        store_id = auth.require_store_id()
        rows = await self._suppliers.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
        )
        total = await self._suppliers.count_for_store(
            store_id, include_inactive=include_inactive, search=search
        )
        return rows, total

    # --- product links ------------------------------------------------------

    async def link_product(
        self,
        auth: AuthContext,
        supplier_id: uuid.UUID,
        payload: ProductSupplierLinkRequest,
        *,
        ip_address: str | None = None,
    ) -> ProductSupplier:
        """Create or update the (product, supplier) pairing and its cost price."""
        store_id = auth.require_store_id()
        supplier = await self._get_owned(supplier_id, store_id)

        product = await self._products.get_for_store(payload.product_id, store_id)
        if product is None:
            raise ProductNotFoundException()

        if payload.is_primary:
            await self._links.clear_primary_for_product(product.id, store_id)

        link = await self._links.get_pairing(product.id, supplier.id, store_id)
        if link is None:
            link = ProductSupplier(
                product_id=product.id,
                supplier_id=supplier.id,
                cost_price=payload.cost_price,
                is_primary=payload.is_primary,
            )
            await self._links.add_and_flush(link)
        else:
            await self._links.update_fields(
                link,
                {"cost_price": payload.cost_price, "is_primary": payload.is_primary},
            )

        await self._audit.record(
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="product_supplier",
            entity_id=link.id,
            metadata={
                "product_id": str(product.id),
                "supplier_id": str(supplier.id),
                "cost_price": str(payload.cost_price),
                "is_primary": payload.is_primary,
            },
            ip_address=ip_address,
        )
        await self._session.commit()
        return link

    async def unlink_product(
        self,
        auth: AuthContext,
        supplier_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        store_id = auth.require_store_id()
        supplier = await self._get_owned(supplier_id, store_id)
        removed = await self._links.delete_pairing(product_id, supplier.id, store_id)
        if removed == 0:
            raise SupplierNotFoundException(
                "This product is not linked to that supplier",
                error_code="PRODUCT_SUPPLIER_NOT_FOUND",
            )
        await self._audit.record(
            action=AuditAction.SUPPLIER_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="product_supplier",
            entity_id=supplier.id,
            metadata={"unlinked_product_id": str(product_id)},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def list_supplier_products(
        self, auth: AuthContext, supplier_id: uuid.UUID
    ) -> Sequence[ProductSupplier]:
        store_id = auth.require_store_id()
        supplier = await self._get_owned(supplier_id, store_id)
        return await self._links.list_for_supplier(supplier.id, store_id)

    async def list_product_suppliers(
        self, auth: AuthContext, product_id: uuid.UUID
    ) -> Sequence[ProductSupplier]:
        store_id = auth.require_store_id()
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            raise ProductNotFoundException()
        return await self._links.list_for_product(product.id, store_id)

    # --- internals ----------------------------------------------------------

    async def _get_owned(
        self, supplier_id: uuid.UUID, store_id: uuid.UUID
    ) -> Supplier:
        supplier = await self._suppliers.get_for_store(supplier_id, store_id)
        if supplier is None:
            # 404 rather than 403: confirming existence would be an enumeration
            # oracle (ARCHITECTURE.md section 3).
            raise SupplierNotFoundException()
        return supplier
