"""Bulk import routes over the real HTTP layer + real Postgres.

The policy under test is all-or-nothing: a file with one bad row must import
nothing at all and must name the offending row by its spreadsheet row number.
"""

from __future__ import annotations

import io
from decimal import Decimal

import pytest

from app.core.enums import Role
from tests.conftest import customer_auth_headers, store_auth_headers

pytestmark = pytest.mark.asyncio

PRODUCT_HEADER = (
    "name,price,currency,unit_quantity,unit_name,low_stock_threshold,"
    "reorder_point,track_inventory,sku,description"
)


def csv_upload(text: str, filename: str = "products.csv") -> dict:
    return {"file": (filename, io.BytesIO(text.encode("utf-8")), "text/csv")}


def xlsx_upload(rows: list[list], filename: str = "products.xlsx") -> dict:
    """Build a real .xlsx in memory so the openpyxl path is genuinely exercised."""
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return {
        "file": (
            filename,
            buffer,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }


# --- products ---------------------------------------------------------------


async def test_import_products_from_csv_creates_every_row(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    body = (
        f"{PRODUCT_HEADER}\n"
        "Blue Mug,95.00,EGP,1,piece,10,20,true,MUG-001,A blue ceramic mug\n"
        "Red Mug,105.50,egp,2,pack,5,15,false,MUG-002,A red ceramic mug\n"
    )
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=csv_upload(body)
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["success"] is True
    assert len(payload["data"]) == 2

    first, second = payload["data"]
    assert first["name"] == "Blue Mug"
    assert first["price"] == "95.00"
    assert first["sku"] == "MUG-001"
    assert first["track_inventory"] is True
    # Currency is upper-cased by the same validator a single create uses.
    assert second["currency"] == "EGP"
    assert second["unit_name"] == "pack"
    assert second["track_inventory"] is False

    # And they are really persisted, not just echoed back.
    listed = await app_client.get("/api/v1/products", headers=headers)
    assert listed.json()["data"]["total"] == 2


async def test_import_products_from_xlsx_creates_every_row(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    rows = [
        PRODUCT_HEADER.split(","),
        ["Steel Bottle", 250, "EGP", 1, "piece", 4, 8, True, "BTL-001", "500ml"],
        ["Glass Jar", 80, "EGP", 1, "piece", 6, 12, True, "JAR-001", "1L jar"],
    ]
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=xlsx_upload(rows)
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert [p["name"] for p in data] == ["Steel Bottle", "Glass Jar"]
    assert data[0]["price"] == "250.00"


async def test_import_products_rejects_whole_batch_when_one_row_is_invalid(
    app_client, store_factory
):
    """A negative price on row 3 must reject rows 2 and 4 as well."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    body = (
        f"{PRODUCT_HEADER}\n"
        "Good One,10.00,EGP,1,piece,1,2,true,OK-001,fine\n"
        "Bad Price,-5.00,EGP,1,piece,1,2,true,BAD-001,negative price\n"
        "Also Good,20.00,EGP,1,piece,1,2,true,OK-002,fine\n"
    )
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=csv_upload(body)
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    rows = error["details"]["rows"]
    # Header is row 1, so the bad line is row 3.
    assert [row["row"] for row in rows] == [3]
    assert rows[0]["field"] == "price"

    # Nothing at all was written: the valid rows did not sneak through.
    listed = await app_client.get("/api/v1/products", headers=headers)
    assert listed.json()["data"]["total"] == 0


async def test_import_products_rejects_a_duplicate_sku_within_the_file(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    body = (
        f"{PRODUCT_HEADER}\n"
        "First,10.00,EGP,1,piece,1,2,true,SAME-001,one\n"
        "Second,20.00,EGP,1,piece,1,2,true,SAME-001,two\n"
    )
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=csv_upload(body)
    )

    assert response.status_code == 422
    rows = response.json()["error"]["details"]["rows"]
    assert rows[0]["row"] == 3
    assert rows[0]["field"] == "sku"

    listed = await app_client.get("/api/v1/products", headers=headers)
    assert listed.json()["data"]["total"] == 0


async def test_import_products_rejects_a_missing_required_column(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    response = await app_client.post(
        "/api/v1/products/import",
        headers=headers,
        files=csv_upload("name,price\nOnly Two,10.00\n"),
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "MISSING_IMPORT_COLUMNS"
    assert "currency" in error["details"]["missing_columns"]


async def test_import_products_rejects_an_unsupported_file_type(
    app_client, store_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)

    response = await app_client.post(
        "/api/v1/products/import",
        headers=headers,
        files={"file": ("notes.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_IMPORT_FORMAT"


async def test_import_products_requires_product_write_permission(
    app_client, store_factory, add_store_member
):
    """An employee holds product:read but not product:write."""
    _, store, _ = await store_factory()
    employee, employee_membership = await add_store_member(
        store.id, Role.STORE_EMPLOYEE
    )
    headers = store_auth_headers(employee, store, employee_membership)

    body = f"{PRODUCT_HEADER}\nNope,10.00,EGP,1,piece,1,2,true,NO-001,blocked\n"
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=csv_upload(body)
    )

    assert response.status_code == 403


async def test_import_products_rejects_a_customer_token(
    app_client, customer_factory
):
    """Identity separation: a customer token is never valid on a store route."""
    user, customer = await customer_factory()
    headers = customer_auth_headers(user, customer)

    body = f"{PRODUCT_HEADER}\nNope,10.00,EGP,1,piece,1,2,true,NO-002,blocked\n"
    response = await app_client.post(
        "/api/v1/products/import", headers=headers, files=csv_upload(body)
    )

    assert response.status_code == 403


# --- purchase order line items ----------------------------------------------


async def _supplier_id(app_client, headers, name: str = "Acme Supply") -> str:
    response = await app_client.post(
        "/api/v1/suppliers", headers=headers, json={"name": name}
    )
    return response.json()["data"]["id"]


async def test_import_purchase_order_builds_one_po_from_the_file(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    supplier_id = await _supplier_id(app_client, headers)
    first = await product_factory(store.id, name="Widget A", sku="WID-A")
    second = await product_factory(store.id, name="Widget B", sku="WID-B")

    body = (
        "product_id,quantity,unit_cost\n"
        f"{first.id},10,12.50\n"
        f"{second.id},4,7.00\n"
    )
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": supplier_id},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "DRAFT"
    assert len(data["items"]) == 2
    # Totals are computed server-side: 10*12.50 + 4*7.00 = 153.00
    assert data["subtotal"] == "153.00"
    assert data["total_cost"] == "153.00"


async def test_import_purchase_order_resolves_products_by_sku(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    supplier_id = await _supplier_id(app_client, headers)
    await product_factory(store.id, name="Widget A", sku="WID-A")

    body = "sku,quantity,unit_cost\nWID-A,6,9.00\n"
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": supplier_id},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 201
    assert response.json()["data"]["total_cost"] == "54.00"


async def test_import_purchase_order_rejects_batch_when_a_product_is_unknown(
    app_client, store_factory, product_factory
):
    """One unresolvable row must prevent the whole purchase order."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    supplier_id = await _supplier_id(app_client, headers)
    known = await product_factory(store.id, name="Widget A", sku="WID-A")

    body = (
        "sku,quantity,unit_cost\n"
        "WID-A,5,10.00\n"
        "DOES-NOT-EXIST,3,10.00\n"
    )
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": supplier_id},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    rows = error["details"]["rows"]
    assert [row["row"] for row in rows] == [3]
    assert rows[0]["field"] == "sku"

    # No purchase order was created for the row that was valid.
    listed = await app_client.get("/api/v1/purchase-orders", headers=headers)
    assert listed.json()["data"]["total"] == 0
    assert known is not None


async def test_import_purchase_order_rejects_a_zero_quantity_row(
    app_client, store_factory, product_factory
):
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    supplier_id = await _supplier_id(app_client, headers)
    await product_factory(store.id, name="Widget A", sku="WID-A")

    body = "sku,quantity,unit_cost\nWID-A,0,10.00\n"
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": supplier_id},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 422
    rows = response.json()["error"]["details"]["rows"]
    assert rows[0]["row"] == 2
    assert "quantity" in (rows[0]["field"] or "")


async def test_import_purchase_order_cannot_reach_another_stores_product(
    app_client, store_factory, product_factory
):
    """Tenant scoping: a foreign product id resolves to nothing, never a line."""
    user, store, membership = await store_factory()
    headers = store_auth_headers(user, store, membership)
    supplier_id = await _supplier_id(app_client, headers)

    _, other_store, _ = await store_factory()
    foreign = await product_factory(other_store.id, name="Foreign", sku="FGN-1")

    body = f"product_id,quantity,unit_cost\n{foreign.id},2,5.00\n"
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": supplier_id},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 422
    rows = response.json()["error"]["details"]["rows"]
    assert rows[0]["row"] == 2
    assert rows[0]["field"] == "product_id"


async def test_import_purchase_order_is_owner_only(
    app_client, store_factory, product_factory, add_store_member
):
    """purchase_order:manage is OWNER-only; a manager must be refused."""
    _, store, _ = await store_factory()
    await product_factory(store.id, name="Widget A", sku="WID-A")
    manager, manager_membership = await add_store_member(
        store.id, Role.STORE_MANAGER
    )
    headers = store_auth_headers(manager, store, manager_membership)

    body = "sku,quantity,unit_cost\nWID-A,1,5.00\n"
    response = await app_client.post(
        "/api/v1/purchase-orders/import",
        headers=headers,
        data={"supplier_id": str(store.id)},
        files=csv_upload(body, filename="lines.csv"),
    )

    assert response.status_code == 403
