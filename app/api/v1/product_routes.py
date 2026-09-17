"""Product endpoints (Sections 9, 10). Thin controllers only."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.core import product_image_storage
from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.product import (
    ProductCreateRequest,
    ProductImageCreateRequest,
    ProductImageResponse,
    ProductResponse,
    ProductUpdateRequest,
    PublicProductResponse,
)
from app.core.config import settings
from app.services.bulk_import_service import BulkImportService
from app.services.product_service import ProductService

router = APIRouter(prefix="/products", tags=["products"], responses=ERROR_RESPONSES)

# Separate, unauthenticated router: product photo files. Kept out of
# `/products/{product_id}/...` on purpose so its path segments never have to
# be disambiguated against the authenticated image routes below (an
# `{image_id}` vs. a `{filename}` segment in the same position would be
# ambiguous to route on). Registered in app/api/v1/router.py under the same
# `/api/v1` prefix as everything else, so a served photo's full URL is e.g.
# `{api_base}/media/products/{store_id}/{product_id}/{filename}`.
media_router = APIRouter(prefix="/media/products", tags=["products"])


def get_product_service(session: DbSession) -> ProductService:
    return ProductService(session)


def get_bulk_import_service(session: DbSession) -> BulkImportService:
    return BulkImportService(session)


ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]
BulkImportServiceDep = Annotated[
    BulkImportService, Depends(get_bulk_import_service)
]


# --- public / customer read path --------------------------------------------


@router.get(
    "/search",
    response_model=SuccessResponse[list[PublicProductResponse]],
    summary="Search products across active stores",
)
async def search_products(
    service: ProductServiceDep,
    query: str | None = None,
    store_id: UUID | None = None,
    max_price: Decimal | None = None,
    city: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    products = await service.search_public(
        query=query,
        store_id=store_id,
        max_price=max_price,
        city=city,
        limit=limit,
        offset=offset,
    )
    return ok([PublicProductResponse.model_validate(p) for p in products])


@router.get(
    "/{product_id}/public",
    response_model=SuccessResponse[PublicProductResponse],
    summary="Get a single product's public listing",
)
async def get_public_product(product_id: UUID, service: ProductServiceDep) -> dict:
    product = await service.get_public(product_id)
    return ok(PublicProductResponse.model_validate(product))


# --- store-side CRUD ----------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ProductResponse],
    summary="Create a product in the caller's store",
)
async def create_product(
    payload: ProductCreateRequest,
    service: ProductServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    product = await service.create(auth, payload, ip_address=ip)
    return ok(ProductResponse.model_validate(product), message="Product created")


@router.post(
    "/import",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[list[ProductResponse]],
    summary="Bulk-create products from a .csv or .xlsx file",
    description=(
        "Upload a spreadsheet to create many products at once. Required "
        "columns: name, price, currency, unit_quantity, unit_name, "
        "low_stock_threshold, reorder_point, track_inventory, sku, "
        "description. The header is row 1, so data starts at row 2.\n\n"
        "**All-or-nothing:** every row is validated before anything is "
        "written. If any row fails, nothing is imported and the response is a "
        "422 VALIDATION_ERROR whose `details.rows` lists each bad row by its "
        "spreadsheet row number. Rows are held to exactly the same rules as a "
        "single POST /products."
    ),
)
async def import_products(
    service: BulkImportServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
    file: Annotated[UploadFile, File(description="A .csv or .xlsx file")],
) -> dict:
    payload = await file.read()
    products = await service.import_products(
        auth,
        filename=file.filename,
        content_type=file.content_type,
        payload=payload,
        ip_address=ip,
    )
    return ok(
        [ProductResponse.model_validate(p) for p in products],
        message=f"{len(products)} products imported",
    )


@router.get(
    "",
    response_model=SuccessResponse[PagedResult[ProductResponse]],
    summary="List the caller's store products",
)
async def list_products(
    service: ProductServiceDep,
    auth: StoreAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    include_inactive: bool = True,
    search: str | None = None,
    category_id: UUID | None = None,
    uncategorised: Annotated[
        bool,
        Query(description="Return only products with no category (overrides category_id)"),
    ] = False,
) -> dict:
    rows, total = await service.list_for_store(
        auth,
        limit=limit,
        offset=offset,
        include_inactive=include_inactive,
        search=search,
        category_id=category_id,
        uncategorised_only=uncategorised,
    )
    return ok(
        PagedResult(
            items=[ProductResponse.model_validate(p) for p in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{product_id}",
    response_model=SuccessResponse[ProductResponse],
    summary="Get a product owned by the caller's store",
)
async def get_product(
    product_id: UUID, service: ProductServiceDep, auth: StoreAuth
) -> dict:
    product = await service.get(auth, product_id)
    return ok(ProductResponse.model_validate(product))


@router.patch(
    "/{product_id}",
    response_model=SuccessResponse[ProductResponse],
    summary="Update a product owned by the caller's store",
)
async def update_product(
    product_id: UUID,
    payload: ProductUpdateRequest,
    service: ProductServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    product = await service.update(auth, product_id, payload, ip_address=ip)
    return ok(ProductResponse.model_validate(product), message="Product updated")


@router.delete(
    "/{product_id}",
    response_model=SuccessResponse[None],
    summary="Soft-delete a product (Section 49)",
)
async def delete_product(
    product_id: UUID,
    service: ProductServiceDep,
    ip: ClientIp,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_DELETE))
    ],
) -> dict:
    await service.soft_delete(auth, product_id, ip_address=ip)
    return ok(None, message="Product deleted")


# --- images ---------------------------------------------------------------


@router.post(
    "/{product_id}/images",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ProductImageResponse],
    summary="Attach an image to a product",
)
async def add_product_image(
    product_id: UUID,
    payload: ProductImageCreateRequest,
    service: ProductServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
) -> dict:
    image = await service.add_image(auth, product_id, payload)
    return ok(ProductImageResponse.model_validate(image), message="Image added")


@router.get(
    "/{product_id}/images",
    response_model=SuccessResponse[list[ProductImageResponse]],
    summary="List a product's images",
)
async def list_product_images(
    product_id: UUID, service: ProductServiceDep, auth: StoreAuth
) -> dict:
    images = await service.list_images(auth, product_id)
    return ok([ProductImageResponse.model_validate(i) for i in images])


@router.post(
    "/{product_id}/images/upload",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ProductImageResponse],
    summary="Upload a photo file and attach it to a product",
    description=(
        "Multipart upload (JPEG/PNG/WEBP, "
        f"max {settings.product_image_max_bytes // (1024 * 1024)}MB). Saves "
        "the file to the server's local disk and creates the image row in "
        "one call — for a caller that already has a hosted URL, use POST "
        "`/{product_id}/images` instead."
    ),
)
async def upload_product_image(
    product_id: UUID,
    service: ProductServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_WRITE))
    ],
    file: Annotated[UploadFile, File(description="A .jpg, .png, or .webp file")],
    is_primary: Annotated[bool, Form()] = False,
) -> dict:
    data = await file.read()
    image = await service.upload_image(
        auth,
        product_id,
        content_type=file.content_type,
        data=data,
        is_primary=is_primary,
    )
    return ok(ProductImageResponse.model_validate(image), message="Image uploaded")


@router.delete(
    "/{product_id}/images/{image_id}",
    response_model=SuccessResponse[None],
    summary="Remove an image from a product",
)
async def delete_product_image(
    product_id: UUID,
    image_id: UUID,
    service: ProductServiceDep,
    auth: Annotated[
        StoreAuth, Depends(require_permission(Permission.PRODUCT_DELETE))
    ],
) -> dict:
    await service.delete_image(auth, product_id, image_id)
    return ok(None, message="Image removed")


@media_router.get(
    "/{store_id}/{product_id}/{filename}",
    summary="Fetch a locally-stored product photo",
    description=(
        "Public — no auth — the same as any product photo on a storefront. "
        "Only serves files this API itself saved via the upload route above."
    ),
)
async def serve_product_image(
    store_id: UUID, product_id: UUID, filename: str
) -> Response:
    path = product_image_storage.resolve_for_read(
        store_id=store_id, product_id=product_id, filename=filename
    )
    if not path.is_file():
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    return Response(
        content=path.read_bytes(),
        media_type=product_image_storage.content_type_for_filename(filename),
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
