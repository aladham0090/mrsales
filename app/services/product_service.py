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
from app.core import product_image_storage
from app.core.exceptions import (
    CategoryNotFoundException,
    ConflictException,
    NotFoundException,
    ProductNotFoundException,
    ValidationException,
)
from app.core.security import AuthContext
from app.models.product import Product, ProductImage
from app.models.product_price_history import ProductPriceHistory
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

        # SQL reporting round: Product.price had zero history before this —
        # every change was silently lossy. Capture it here, the one place a
        # price can change, before the new value overwrites the old one.
        old_price = product.price
        new_price = values.get("price")

        await self._products.update_fields(product, values)

        if new_price is not None and new_price != old_price:
            self._session.add(
                ProductPriceHistory(
                    product_id=product.id,
                    old_price=old_price,
                    new_price=new_price,
                    changed_by_user_id=auth.user_id,
                )
            )
            await self._audit.record(
                action=AuditAction.PRODUCT_PRICE_CHANGED,
                actor_user_id=auth.user_id,
                store_id=store_id,
                entity_type="product",
                entity_id=product.id,
                metadata={"old_price": str(old_price), "new_price": str(new_price)},
                ip_address=ip_address,
            )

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

    async def upload_image(
        self,
        auth: AuthContext,
        product_id: uuid.UUID,
        *,
        content_type: str | None,
        data: bytes,
        is_primary: bool,
    ) -> ProductImage:
        """Save an uploaded file to local disk and attach it in one call
        (Enhance.txt follow-up — the JSON-body `add_image` above still exists
        for a caller that already has a hosted URL; this is the multipart
        path for an actual photo picked on a phone or a browser)."""
        store_id = auth.require_store_id()
        await self._get_owned(product_id, store_id)
        storage_url, _ = await product_image_storage.save_upload(
            store_id=store_id,
            product_id=product_id,
            content_type=content_type,
            data=data,
        )
        if is_primary:
            await self._images.clear_primary(product_id)
        sort_order = await self._images.count_for_product(product_id)
        image = ProductImage(
            product_id=product_id,
            storage_url=storage_url,
            sort_order=sort_order,
            is_primary=is_primary,
        )
        await self._images.add_and_flush(image)
        await self._session.commit()
        return image

    async def delete_image(
        self, auth: AuthContext, product_id: uuid.UUID, image_id: uuid.UUID
    ) -> None:
        store_id = auth.require_store_id()
        await self._get_owned(product_id, store_id)
        image = await self._images.get_for_store(image_id, store_id)
        if image is None or image.product_id != product_id:
            raise NotFoundException("Image was not found")
        # Only ever unlink files this module wrote (storage_url matches its
        # own `products/{store}/{product}/{file}` convention) — an image
        # attached via the older JSON-URL endpoint may point anywhere and is
        # not ours to touch on disk.
        expected_prefix = f"media/products/{store_id}/{product_id}/"
        if image.storage_url.startswith(expected_prefix):
            product_image_storage.delete_file(
                store_id=store_id,
                product_id=product_id,
                filename=image.storage_url[len(expected_prefix) :],
            )
        await self._images.hard_delete(image_id)
        await self._session.commit()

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
        category_id: uuid.UUID | None = None,
        business_category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Sequence[Product]:
        return await self._products.search_public(
            query=query,
            store_id=store_id,
            max_price=max_price,
            city=city,
            category_id=category_id,
            business_category=business_category,
            limit=limit,
            offset=offset,
        )

    async def list_categories_public(self, store_id: uuid.UUID) -> Sequence:
        """Active categories of one store, for the agent to look up a
        category id before narrowing a search to it."""
        return await self._products.list_categories_public(store_id)

    # --- internals ----------------------------------------------------------

    async def _get_owned(self, product_id: uuid.UUID, store_id: uuid.UUID) -> Product:
        product = await self._products.get_for_store(product_id, store_id)
        if product is None:
            # 404, not 403: a cross-store id must not be confirmed to exist.
            raise ProductNotFoundException()
        return product
