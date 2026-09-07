"""ProductService — Sections 9, 10, 29, 49.

Tenant scope always comes from the `AuthContext`, never from a request body.
Removal is soft-delete only: historical order items must keep resolving
(Section 49).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import AuditAction
from app.core.exceptions import (
    CategoryNotFoundException,
    ConflictException,
    ProductNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.product import Product, ProductImage
from app.repositories.audit_repository import AuditRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import (
    ProductImageRepository,
    ProductRepository,
)
from app.schemas.product import (
    ProductCreateRequest,
    ProductImageCreateRequest,
    ProductUpdateRequest,
)


class ProductService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._products = ProductRepository(session)
        self._images = ProductImageRepository(session)
        self._categories = CategoryRepository(session)
        self._audit = AuditRepository(session)

    async def _assert_category_owned(
        self, store_id: uuid.UUID, category_id: uuid.UUID | None
    ) -> None:
        """A product may only be filed under a live category of the same
        store. A cross-store or deleted category id is a 404."""
        if category_id is None:
            return
        if await self._categories.get_for_store(category_id, store_id) is None:
            raise CategoryNotFoundException()

    # --- store-side ---------------------------------------------------------

    async def create(
        self,
        auth: AuthContext,
        payload: ProductCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> Product:
        store_id = auth.require_store_id()
        if payload.sku and await self._products.sku_exists_in_store(
            store_id, payload.sku
        ):
            raise ConflictException(
                "A product with this SKU already exists in your store",
                error_code="DUPLICATE_SKU",
            )
        await self._assert_category_owned(store_id, payload.category_id)
        product = Product(
            store_id=store_id,
            category_id=payload.category_id,
            name=payload.name,
            description=payload.description,
            sku=payload.sku,
            price=payload.price,
            currency=payload.currency,
            unit_quantity=payload.unit_quantity,
            unit_name=payload.unit_name,
            is_active=payload.is_active,
            low_stock_threshold=payload.low_stock_threshold,
            reorder_point=payload.reorder_point,
            track_inventory=payload.track_inventory,
        )
        try:
            await self._products.add_and_flush(product)
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictException(
                "A product with this SKU already exists in your store",
                error_code="DUPLICATE_SKU",
            ) from exc

        await self._audit.record(
            action=AuditAction.PRODUCT_CREATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="product",
            entity_id=product.id,
            metadata={"name": product.name, "price": str(product.price)},
            ip_address=ip_address,
        )
        await self._session.commit()
        return product

    async def update(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        payload: ProductUpdateRequest,
        *,
        ip_address: str | None = None,
    ) -> Product:
        store_id = auth.require_store_id()
        product = await self._get_owned(product_id, store_id)

        values = payload.model_dump(exclude_unset=True)
        if not values:
            raise ValidationException(
                "No fields to update", error_code="EMPTY_UPDATE"
            )
        new_sku = values.get("sku")
        if new_sku and await self._products.sku_exists_in_store(
            store_id, new_sku, exclude_id=product_id
        ):
            raise ConflictException(
                "A product with this SKU already exists in your store",
                error_code="DUPLICATE_SKU",
            )
        # `category_id` is only in `values` when the client actually sent it;
        # a sent value of null (un-categorise) skips the ownership check.
        if "category_id" in values and values["category_id"] is not None:
            await self._assert_category_owned(store_id, values["category_id"])

        await self._products.update_fields(product, values)
        await self._audit.record(
            action=AuditAction.PRODUCT_UPDATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="product",
            entity_id=product.id,
            metadata={"fields": sorted(values.keys())},
            ip_address=ip_address,
        )
        await self._session.commit()
        return product

    async def soft_delete(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        """Section 49: soft delete only. The row survives for order history."""
        store_id = auth.require_store_id()
        await self._get_owned(product_id, store_id)
        rowcount = await self._products.soft_delete(product_id, store_id)
        if rowcount == 0:  # pragma: no cover - defensive
            raise ProductNotFoundException()
        await self._audit.record(
            action=AuditAction.PRODUCT_DEACTIVATED,
            actor_user_id=auth.user_id,
            store_id=store_id,
            entity_type="product",
            entity_id=product_id,
            metadata={"soft_delete": True},
            ip_address=ip_address,
        )
        await self._session.commit()

    async def get(self, auth: AuthContext, product_id: uuid.UUID) -> Product:
        return await self._get_owned(product_id, auth.require_store_id())

    async def list_for_store(
        self,
        auth: AuthContext,
        *,
        limit: int = 50,
        offset: int = 0,
        include_inactive: bool = True,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        uncategorised_only: bool = False,
    ) -> tuple[Sequence[Product], int]:
        store_id = auth.require_store_id()
        rows = await self._products.list_for_store(
            store_id,
            limit=limit,
            offset=offset,
            include_inactive=include_inactive,
            search=search,
            category_id=category_id,
            uncategorised_only=uncategorised_only,
        )
        total = await self._products.count_for_store(
            store_id,
            include_inactive=include_inactive,
            search=search,
            category_id=category_id,
            uncategorised_only=uncategorised_only,
        )
        return rows, total

    # --- images -------------------------------------------------------------

    async def add_image(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        payload: ProductImageCreateRequest,
    ) -> ProductImage:
        store_id = auth.require_store_id()
        await self._get_owned(product_id, store_id)
        image = ProductImage(
            product_id=product_id,
            storage_url=payload.storage_url,
            sort_order=payload.sort_order,
            is_primary=payload.is_primary,
        )
        await self._images.add_and_flush(image)
        await self._session.commit()
        return image

    async def list_images(
        self, auth: AuthContext, product_id: uuid.UUID
    ) -> Sequence[ProductImage]:
        store_id = auth.require_store_id()
        await self._get_owned(product_id, store_id)
        return await self._images.list_for_product(product_id, store_id)

    # --- customer / AI read path -------------------------------------------

    async def get_public(self, product_id: uuid.UUID) -> Product:
        """No tenant context: compensated by requiring an ACTIVE store."""
        product = await self._products.get_public(product_id)
        if product is None:
            raise ProductNotFoundException()
        return product

    async def search_public(
        self,
        *,
        query: str | None = None,
        store_id: uuid.UUID | None = None,
        max_price: Decimal | None = None,
        city: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Sequence[Product]:
        return await self._products.search_public(
            query=query,
            store_id=store_id,
            max_price=max_price,
            city=city,
            limit=limit,
            offset=offset,
        )

    # --- internals ----------------------------------------------------------

    async def _get_owned(self, product_id: uuid.UUID, store_id: uuid.UUID) -> Product:
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            # 404, not 403: a cross-store id must not be confirmed to exist.
            raise ProductNotFoundException()
        return product
