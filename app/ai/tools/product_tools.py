"""Product/store discovery tools — Section 24 / 44.

Read-only, public-scoped (no store_id required from the caller): these back
the "browse and discover" half of a shopping conversation. Retrieval here is
deterministic SQL (ARCHITECTURE.md section 13's retrieval note) — a keyword
search now, with the semantic/pgvector path stubbed behind the same
`ProductService.search_public` interface for later.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.ai.tools.base import Tool, ToolArgs, ToolContext, ToolResult
from app.core.exceptions import ProductNotFoundException
from app.services.location_service import LocationService
from app.services.product_service import ProductService
from app.services.store_service import StoreService


class SearchProductsArgs(ToolArgs):
    query: str | None = Field(default=None, max_length=200)
    store_id: UUID | None = None
    max_price: Decimal | None = Field(default=None, ge=0)
    city: str | None = Field(default=None, max_length=120)
    category_id: UUID | None = Field(
        default=None,
        description=(
            "Narrow to one store's own category (call list_categories on "
            "that store_id first to get its category ids). Only meaningful "
            "together with store_id — a category belongs to one store."
        ),
    )
    business_category: str | None = Field(
        default=None,
        max_length=100,
        description=(
            "Narrow to every store tagged with this business category "
            "(e.g. 'electronics'), as the customer said it, independent of "
            "store_id. Prefer this over a bare keyword when the customer "
            "names a kind of shop rather than a specific product."
        ),
    )


class SearchProductsTool(Tool):
    name = "search_products"
    description = (
        "Search products across active stores by keyword, optionally "
        "filtered by store, maximum price, city, a store's own category, "
        "or a platform-wide business category. Always narrow with "
        "category_id or business_category when the customer's request "
        "implies a kind of product (e.g. laptops -> electronics) instead "
        "of returning everything and filtering in the reply."
    )
    args_model = SearchProductsArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, SearchProductsArgs)
        service = ProductService(ctx.session)
        products = await service.search_public(
            query=args.query,
            store_id=args.store_id,
            max_price=args.max_price,
            city=args.city,
            category_id=args.category_id,
            business_category=args.business_category,
            limit=10,
        )
        if not products:
            return ToolResult.success(products=[], message="No matching products found.")
        return ToolResult.success(
            products=[
                {
                    "id": str(p.id),
                    "store_id": str(p.store_id),
                    "name": p.name,
                    "price": str(p.price),
                    "currency": p.currency,
                }
                for p in products
            ]
        )


class ListCategoriesArgs(ToolArgs):
    store_id: UUID


class ListCategoriesTool(Tool):
    name = "list_categories"
    description = (
        "List one store's active product categories (id + name). Call this "
        "before search_products' category_id when you know which store the "
        "customer wants but not that store's category ids."
    )
    args_model = ListCategoriesArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, ListCategoriesArgs)
        categories = await ProductService(ctx.session).list_categories_public(
            args.store_id
        )
        return ToolResult.success(
            categories=[{"id": str(c.id), "name": c.name} for c in categories]
        )


class GetProductDetailsArgs(ToolArgs):
    product_id: UUID


class GetProductDetailsTool(Tool):
    name = "get_product_details"
    description = "Get full details for one product by id, including price."
    args_model = GetProductDetailsArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, GetProductDetailsArgs)
        service = ProductService(ctx.session)
        try:
            product = await service.get_public(args.product_id)
        except ProductNotFoundException:
            return ToolResult.failure("That product could not be found.")
        return ToolResult.success(
            id=str(product.id),
            store_id=str(product.store_id),
            name=product.name,
            description=product.description,
            price=str(product.price),
            currency=product.currency,
            unit_name=product.unit_name,
        )


class ListStoresArgs(ToolArgs):
    limit: int = Field(default=20, ge=1, le=50)
    business_category: str | None = Field(
        default=None,
        max_length=100,
        description=(
            "Optional business category to filter by (e.g. 'electronics', "
            "'clothing'), as the customer said it. Filtered in SQL, not by "
            "scanning every store — prefer this over listing everything when "
            "the customer names a kind of store or product."
        ),
    )


class ListStoresTool(Tool):
    name = "list_stores"
    description = (
        "List active stores on the platform, optionally filtered to one "
        "business category. Each store includes its portfolio notes, which "
        "describe what it does and does not sell/do — read those before "
        "recommending a store for something specific."
    )
    args_model = ListStoresArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, ListStoresArgs)
        stores = await StoreService(ctx.session).list_public(
            limit=args.limit, business_category=args.business_category
        )
        return ToolResult.success(
            stores=[
                {
                    "id": str(s.id),
                    "name": s.name,
                    "business_category": s.business_category,
                    "portfolio_notes": s.portfolio_notes,
                }
                for s in stores
            ]
        )


class FindNearbyStoresArgs(ToolArgs):
    latitude: Decimal = Field(ge=-90, le=90)
    longitude: Decimal = Field(ge=-180, le=180)
    radius_km: Decimal = Field(default=Decimal("10"), gt=0, le=200)


class FindNearbyStoresTool(Tool):
    name = "get_nearby_stores"
    description = (
        "Find active stores near a given latitude/longitude, sorted by "
        "distance. Use when the customer asks what's near them."
    )
    args_model = FindNearbyStoresArgs

    async def run(self, ctx: ToolContext, args: ToolArgs) -> ToolResult:
        assert isinstance(args, FindNearbyStoresArgs)
        results = await LocationService(ctx.session).find_nearby_stores(
            latitude=args.latitude, longitude=args.longitude, radius_km=args.radius_km
        )
        return ToolResult.success(
            stores=[
                {
                    "store_id": str(r.store_id),
                    "store_name": r.store_name,
                    "address": r.address,
                    "distance_km": str(r.distance_km),
                }
                for r in results
            ]
        )
