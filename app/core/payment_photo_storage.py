"""Local-disk storage for customer-submitted payment verification photos
(payment-photo-verification round). Same convention as
`product_image_storage.py`: self-hosted on the VPS's own filesystem, never a
third-party object store.

Files live under `{settings.payment_photo_upload_dir}/{order_id}/{uuid}.{ext}`
— namespaced by order only (not by customer/store) since a payment photo is
never customer-browsable the way a product photo is; it is only ever read
back by the verification pipeline and, if needed, store/platform support.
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
    path = Path(settings.payment_photo_upload_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _order_dir(order_id: uuid.UUID) -> Path:
    path = _base_dir() / str(order_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_upload(
    *, order_id: uuid.UUID, content_type: str | None, data: bytes
) -> tuple[str, str]:
    """Validate and persist an uploaded payment photo. Returns
    (storage_url, filename), same relative-path discipline as
    `product_image_storage.save_upload`."""
    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise InvalidImageUploadException(
            "Only JPEG, PNG, or WEBP images are accepted",
            details={"content_type": content_type},
        )
    if len(data) > settings.payment_photo_max_bytes:
        raise InvalidImageUploadException(
            "Image is too large",
            details={
                "max_bytes": settings.payment_photo_max_bytes,
                "received_bytes": len(data),
            },
        )
    if not data:
        raise InvalidImageUploadException("Uploaded file is empty")

    extension = _ALLOWED_CONTENT_TYPES[content_type]
    filename = f"{uuid.uuid4()}.{extension}"
    file_path = _order_dir(order_id) / filename
    file_path.write_bytes(data)

    storage_url = f"media/payment_photos/{order_id}/{filename}"
    return storage_url, filename


def read_bytes(*, order_id: uuid.UUID, filename: str) -> bytes:
    """Reads a stored photo back for the verification pipeline. `filename`
    only ever comes from a `storage_url` this module itself wrote, but the
    same traversal guard as `product_image_storage.resolve_for_read` applies
    regardless."""
    if "/" in filename or "\\" in filename or filename in {"..", "."}:
        raise InvalidImageUploadException("Invalid image filename")
    candidate = (_order_dir(order_id) / filename).resolve()
    expected_parent = _order_dir(order_id).resolve()
    if candidate.parent != expected_parent:
        raise InvalidImageUploadException("Invalid image filename")
    if not candidate.is_file():
        raise InvalidImageUploadException("Stored image could not be found")
    return candidate.read_bytes()


def content_type_for_filename(filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    for content_type, ext in _ALLOWED_CONTENT_TYPES.items():
        if ext == extension:
            return content_type
    return "application/octet-stream"
