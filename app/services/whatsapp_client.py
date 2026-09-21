"""WhatsAppClient — outbound sends via Meta's WhatsApp Cloud API
(WhatsApp/Telegram connector round).

One store, one number, one permanent access token + phone_number_id (Meta
Business setup, done outside this app). This client only sends a plain text
reply back to the sender who just messaged in; it never initiates a
conversation (Meta's 24-hour messaging window rules are the store's/Meta's
concern, not enforced here).
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

_GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=10.0, pool=5.0)


class WhatsAppClient:
    def __init__(self, *, access_token: str, phone_number_id: str) -> None:
        self._access_token = access_token
        self._phone_number_id = phone_number_id

    async def send_text(self, *, to: str, text: str) -> bool:
        """Sends a plain text message. Returns False (logged, never raised)
        on failure — a failed outbound send must not break the webhook's own
        200 response to Meta, or Meta will retry-storm the same inbound
        message."""
        url = f"{_GRAPH_API_BASE}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text},
        }
        headers = {"Authorization": f"Bearer {self._access_token}"}
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.post(url, json=payload, headers=headers)
            if response.status_code >= 400:
                logger.warning(
                    "WhatsApp send failed: status=%s body=%s",
                    response.status_code,
                    response.text[:500],
                )
                return False
            return True
        except httpx.HTTPError as exc:
            logger.warning("WhatsApp send raised: %s", exc)
            return False
