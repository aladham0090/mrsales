"""BulkImportService — spreadsheet import for products and purchase orders.

Policy: **all-or-nothing**. Every row is validated in a dry-run pass before
anything is written. If a single row fails, nothing is created and the caller
receives one `VALIDATION_ERROR` listing every bad row by its spreadsheet line
number. This matches the transactional discipline used everywhere else in the
codebase (an order either fully happens or does not happen at all) and avoids
the worst failure mode of a partial import: the owner cannot tell which rows
landed, and re-uploading duplicates the ones that did.

Validation reuses the *same* Pydantic request models the single-record
endpoints use — `ProductCreateRequest` and `PurchaseOrderLineInput` — so a
bulk-imported row can never be accepted under looser rules than a single POST.
Creation then goes through `ProductService` / `PurchaseOrderService`, so audit
logging, SKU-conflict handling and server-side pricing all behave identically.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationException
from app.core.security import AuthContext
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.repositories.product_repository import ProductRepository
from app.schemas.bulk_import import RowError
from app.schemas.product import ProductCreateRequest
from app.schemas.purchase_order import (
    PurchaseOrderCreateRequest,
    PurchaseOrderLineInput,
)
from app.services.product_service import ProductService
from app.services.purchase_order_service import PurchaseOrderService
from app.services.tabular_import import FIRST_DATA_ROW, parse_tabular_upload

# Columns the uploaded product file must contain. Every one of these maps
# directly onto a ProductCreateRequest field.
PRODUCT_COLUMNS: frozenset[str] = frozenset(
    {
        "name",
        "price",
        "currency",
        "unit_quantity",
        "unit_name",
        "low_stock_threshold",
        "reorder_point",
        "track_inventory",
        "sku",
        "description",
    }
)

# A purchase order line identifies its product by id, sku, or name — whichever
# column the owner's spreadsheet happens to carry. At least one must be present.
PURCHASE_ORDER_PRODUCT_KEYS = ("product_id", "sku", "product_name")
PURCHASE_ORDER_COLUMNS: frozenset[str] = frozenset({"quantity"})

_TRUE = {"true", "t", "yes", "y", "1"}
_FALSE = {"false", "f", "no", "n", "0"}

# Money is NUMERIC(12,2) everywhere in this codebase.
_MONEY = Decimal("0.01")


class BulkImportService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._products = ProductService(session)
        self._product_repo = ProductRepository(session)
        self._purchase_orders = PurchaseOrderService(session)

    # --- products -----------------------------------------------------------

    async def import_products(
        self,
        auth: AuthContext,
        *,
        filename: str | None,
        content_type: str | None,
        payload: bytes,
        ip_address: str | None = None,
    ) -> list[Product]:
        """Validate every row, then create them all. Never partially."""
        store_id = auth.require_store_id()
        rows = parse_tabular_upload(
            filename=filename,
            content_type=content_type,
            payload=payload,
            required_columns=PRODUCT_COLUMNS,
        )

        errors: list[RowError] = []
        requests: list[ProductCreateRequest] = []
        # SKUs already used by this file, so two rows cannot claim the same one.
        skus_in_file: dict[str, int] = {}

        for offset, row in enumerate(rows):
            row_number = FIRST_DATA_ROW + offset
            request = self._build_product_request(row, row_number, errors)
            if request is None:
                continue

            if request.sku:
                duplicate_row = skus_in_file.get(request.sku)
                if duplicate_row is not None:
                    errors.append(
                        RowError(
                            row=row_number,
                            field="sku",
                            issue=(
                                f"SKU '{request.sku}' is already used on row "
                                f"{duplicate_row} of this file"
                            ),
                        )
                    )
                    continue
                if await self._product_repo.sku_exists_in_store(store_id, request.sku):
                    errors.append(
                        RowError(
                            row=row_number,
                            field="sku",
                            issue=(
                                f"SKU '{request.sku}' already exists in your store"
                            ),
                        )
                    )
                    continue
                skus_in_file[request.sku] = row_number

            requests.append(request)

        _reject_if_any(errors, rows_read=len(rows))

        created: list[Product] = []
        for request in requests:
            created.append(
                await self._products.create(auth, request, ip_address=ip_address)
            )
        return created

    def _build_product_request(
        self, row: dict[str, Any], row_number: int, errors: list[RowError]
    ) -> ProductCreateRequest | None:
        """Coerce one spreadsheet row into a validated create request.

        Blank optional cells are dropped rather than passed as None, so the
        schema's own defaults apply exactly as they do for a JSON body that
        omits the field.
        """
        candidate: dict[str, Any] = {}
        for field in ("name", "sku", "description", "currency", "unit_name"):
            value = row.get(field)
            if value is not None:
                candidate[field] = str(value)

        for field in ("price", "unit_quantity", "low_stock_threshold", "reorder_point"):
            value = row.get(field)
            if value is None:
                continue
            try:
                parsed = Decimal(str(value))
                # An .xlsx numeric cell arrives as 250, a CSV cell as "250.00".
                # Quantise money so both files produce an identically shaped
                # response; the NUMERIC(12,2) column stores the same value
                # either way, but the create response echoes the in-memory
                # Decimal before it is read back.
                candidate[field] = (
                    parsed.quantize(_MONEY) if field == "price" else parsed
                )
            except (InvalidOperation, ValueError):
                errors.append(
                    RowError(
                        row=row_number,
                        field=field,
                        issue=f"'{value}' is not a valid number",
                    )
                )
                return None

        track = row.get("track_inventory")
        if track is not None:
            parsed = _parse_bool(track)
            if parsed is None:
                errors.append(
                    RowError(
                        row=row_number,
                        field="track_inventory",
                        issue=f"'{track}' is not true/false",
                    )
                )
                return None
            candidate["track_inventory"] = parsed

        try:
            # The identical model a single POST /products validates against.
            return ProductCreateRequest(**candidate)
        except ValidationError as exc:
            errors.extend(_row_errors_from_pydantic(exc, row_number))
            return None

    # --- purchase order line items -----------------------------------------

    async def import_purchase_order(
        self,
        auth: AuthContext,
        *,
        supplier_id: uuid.UUID,
        filename: str | None,
        content_type: str | None,
        payload: bytes,
        ip_address: str | None = None,
    ) -> PurchaseOrder:
        """Build ONE new draft purchase order whose lines come from the file."""
        store_id = auth.require_store_id()
        rows = parse_tabular_upload(
            filename=filename,
            content_type=content_type,
            payload=payload,
            required_columns=PURCHASE_ORDER_COLUMNS,
        )

        if not any(key in rows[0] for key in PURCHASE_ORDER_PRODUCT_KEYS):
            raise ValidationException(
                "The file must identify each product by one of: "
                + ", ".join(PURCHASE_ORDER_PRODUCT_KEYS),
                error_code="MISSING_IMPORT_COLUMNS",
                details={
                    "missing_columns": list(PURCHASE_ORDER_PRODUCT_KEYS),
                    "found_columns": sorted(rows[0]),
                },
            )

        errors: list[RowError] = []
        lines: list[PurchaseOrderLineInput] = []
        seen_products: dict[uuid.UUID, int] = {}

        for offset, row in enumerate(rows):
            row_number = FIRST_DATA_ROW + offset
            product_id = await self._resolve_product(row, row_number, store_id, errors)
            if product_id is None:
                continue

            duplicate_row = seen_products.get(product_id)
            if duplicate_row is not None:
                # The service rejects duplicate lines anyway; catching it here
                # names the row instead of failing the whole batch anonymously.
                errors.append(
                    RowError(
                        row=row_number,
                        field="product_id",
                        issue=(
                            "This product is already on row "
                            f"{duplicate_row}; merge the quantities"
                        ),
                    )
                )
                continue

            candidate: dict[str, Any] = {"product_id": product_id}
            for field in ("quantity", "unit_cost"):
                value = row.get(field)
                if value is None:
                    continue
                try:
                    candidate[field] = Decimal(str(value))
                except (InvalidOperation, ValueError):
                    errors.append(
                        RowError(
                            row=row_number,
                            field=field,
                            issue=f"'{value}' is not a valid number",
                        )
                    )
                    candidate = {}
                    break
            if not candidate:
                continue

            try:
                # The identical model the JSON purchase-order create validates.
                lines.append(PurchaseOrderLineInput(**candidate))
            except ValidationError as exc:
                errors.extend(_row_errors_from_pydantic(exc, row_number))
                continue

            seen_products[product_id] = row_number

        _reject_if_any(errors, rows_read=len(rows))

        # One draft PO for the whole file; the service prices it server-side and
        # rejects an inactive/foreign supplier exactly as the JSON route does.
        return await self._purchase_orders.create_draft(
            auth,
            PurchaseOrderCreateRequest(supplier_id=supplier_id, items=lines),
            ip_address=ip_address,
        )

    async def _resolve_product(
        self,
        row: dict[str, Any],
        row_number: int,
        store_id: uuid.UUID,
        errors: list[RowError],
    ) -> uuid.UUID | None:
        """Resolve a row's product by id, then sku, then exact name.

        Every lookup is tenant-scoped, so a product id belonging to another
        store resolves to nothing and is reported as not found — never silently
        accepted.
        """
        raw_id = row.get("product_id")
        if raw_id is not None:
            try:
                product_id = uuid.UUID(str(raw_id))
            except ValueError:
                errors.append(
                    RowError(
                        row=row_number,
                        field="product_id",
                        issue=f"'{raw_id}' is not a valid product id",
                    )
                )
                return None
            product = await self._product_repo.get_for_store(product_id, store_id)
            if product is None:
                errors.append(
                    RowError(
                        row=row_number,
                        field="product_id",
                        issue=f"No product '{raw_id}' exists in your store",
                    )
                )
                return None
            return product.id

        sku = row.get("sku")
        if sku is not None:
            product = await self._product_repo.get_by_sku_for_store(store_id, str(sku))
            if product is None:
                errors.append(
                    RowError(
                        row=row_number,
                        field="sku",
                        issue=f"No product with SKU '{sku}' exists in your store",
                    )
                )
                return None
            return product.id

        name = row.get("product_name")
        if name is not None:
            matches = await self._product_repo.find_by_exact_name_for_store(
                store_id, str(name)
            )
            if not matches:
                errors.append(
                    RowError(
                        row=row_number,
                        field="product_name",
                        issue=f"No product named '{name}' exists in your store",
                    )
                )
                return None
            if len(matches) > 1:
                # Guessing between same-named products would silently order the
                # wrong thing and cost real money.
                errors.append(
                    RowError(
                        row=row_number,
                        field="product_name",
                        issue=(
                            f"{len(matches)} products are named '{name}'; "
                            "identify this row by sku or product_id instead"
                        ),
                    )
                )
                return None
            return matches[0].id

        errors.append(
            RowError(
                row=row_number,
                field="product_id",
                issue="The row identifies no product (product_id, sku or product_name)",
            )
        )
        return None


# --- helpers -----------------------------------------------------------------


def _reject_if_any(errors: list[RowError], *, rows_read: int) -> None:
    """All-or-nothing gate: one bad row rejects the whole file."""
    if not errors:
        return
    raise ValidationException(
        f"{len(errors)} row(s) in the file are invalid; nothing was imported",
        details={
            "rows_read": rows_read,
            "error_count": len(errors),
            "rows": [error.model_dump() for error in errors],
        },
    )


def _row_errors_from_pydantic(
    exc: ValidationError, row_number: int
) -> list[RowError]:
    """Turn a Pydantic failure into per-row, per-field errors the owner can act on."""
    return [
        RowError(
            row=row_number,
            field=".".join(str(part) for part in error.get("loc", ())) or None,
            issue=error.get("msg", "is invalid"),
        )
        for error in exc.errors()
    ]


def _parse_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    return None
