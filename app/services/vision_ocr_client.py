"""Google Cloud Vision OCR — optional pre-step for payment photo verification.

Off by default (`settings.google_vision_api_key` unset): `extract_text`
returns `None` immediately, and `PaymentVerificationService` proceeds with
the LLM examining the image directly (it can already read text in images
without OCR). Setting the key later switches this on with no other change —
the extracted text is simply included alongside the image in the LLM call to
improve accuracy on hard-to-read photos.
"""

from __future__ import annotations

import base64
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_VISION_API_URL = "https://vision.googleapis.com/v1/images:annotate"
_TIMEOUT = httpx.Timeout(connect=5.0, read=15.0, write=10.0, pool=5.0)


async def extract_text(image_data: bytes) -> str | None:
    """Returns the raw OCR text Vision found, or None if Vision is not
    configured or the call failed (never raises — this is a best-effort
    accuracy aid, not a required step)."""
    if not settings.google_vision_api_key:
        return None

    payload = {
        "requests": [
            {
                "image": {"content": base64.b64encode(image_data).decode("ascii")},
                "features": [{"type": "TEXT_DETECTION"}],
            }
        ]
    }
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.post(
                _VISION_API_URL,
                params={"key": settings.google_vision_api_key},
                json=payload,
            )
        if response.status_code >= 400:
            logger.warning(
                "Vision OCR failed: status=%s body=%s",
                response.status_code,
                response.text[:500],
            )
            return None
        data = response.json()
        annotations = data.get("responses", [{}])[0].get("textAnnotations", [])
        if not annotations:
            return None
        return annotations[0].get("description")
    except httpx.HTTPError as exc:
        logger.warning("Vision OCR raised: %s", exc)
        return None
