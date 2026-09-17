"""Local-disk storage for product photos (Enhance.txt follow-up).

Self-hosted on the VPS's own filesystem rather than a third-party object
store. Files live under `{settings.product_upload_dir}/{store_id}/
{product_id}/{uuid}.{ext}`, namespaced by store then product so one store
can never guess or overwrite another's files. The `storage_url` persisted
on `ProductImage` is a relative path this module also parses, resolved by
`GET /products/{product_id}/images/{filename}` (app/api/v1/product_routes.py)
rather than served directly by nginx.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from app.core.config import settings
from app.core.exceptions import InvalidImageUploadException

_ALLOWED_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _base_dir() -> Path:
    path = Path(settings.product_upload_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _product_dir(store_id: uuid.UUID, product_id: uuid.UUID) -> Path:
    path = _base_dir() / str(store_id) / str(product_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_upload(
    *,
    store_id: uuid.UUID,
    product_id: uuid.UUID,
    content_type: str | None,
    data: bytes,
) -> tuple[str, str]:
    """Validate and persist an uploaded image. Returns (storage_url, filename).

    `storage_url` is a relative path (never an absolute filesystem path or a
    full URL) so the client resolves it against its own configured API base,
    the same way it already resolves every other relative resource in this
    app (see mobile_app/lib/api/api_config.dart).
    """
    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise InvalidImageUploadException(
            "Only JPEG, PNG, or WEBP images are accepted",
            details={"content_type": content_type},
        )
    if len(data) > settings.product_image_max_bytes:
        raise InvalidImageUploadException(
            "Image is too large",
            details={
                "max_bytes": settings.product_image_max_bytes,
                "received_bytes": len(data),
            },
        )
    if not data:
        raise InvalidImageUploadException("Uploaded file is empty")

    extension = _ALLOWED_CONTENT_TYPES[content_type]
    filename = f"{uuid.uuid4()}.{extension}"
    file_path = _product_dir(store_id, product_id) / filename
    file_path.write_bytes(data)

    # Relative to the API root (`{api_base}/`), matching how the Flutter
    # client already resolves every other relative resource against its
    # configured base URL — never an absolute filesystem path or a
    # full URL baked in server-side. Must match media_router's prefix
    # in app/api/v1/product_routes.py (`/media/products/...`).
    storage_url = f"media/products/{store_id}/{product_id}/{filename}"
    return storage_url, filename


def resolve_for_read(
    *, store_id: uuid.UUID, product_id: uuid.UUID, filename: str
) -> Path:
    """Resolve a filename to an on-disk path for GET, rejecting traversal.

    `filename` comes straight off the URL path, so it is never trusted as a
    path component beyond a single segment — no `..`, no `/`.
    """
    if "/" in filename or "\\" in filename or filename in {"..", "."}:
        raise InvalidImageUploadException("Invalid image filename")
    candidate = (_product_dir(store_id, product_id) / filename).resolve()
    expected_parent = _product_dir(store_id, product_id).resolve()
    if candidate.parent != expected_parent:
        raise InvalidImageUploadException("Invalid image filename")
    return candidate


def delete_file(*, store_id: uuid.UUID, product_id: uuid.UUID, filename: str) -> None:
    path = resolve_for_read(store_id=store_id, product_id=product_id, filename=filename)
    path.unlink(missing_ok=True)


def content_type_for_filename(filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    for content_type, ext in _ALLOWED_CONTENT_TYPES.items():
        if ext == extension:
            return content_type
    return "application/octet-stream"
