"""TelegramClient — outbound sends via the Telegram Bot API
(WhatsApp/Telegram connector round).

One store, one bot, one token from @BotFather (the store owner's own setup,
done outside this app). This client only sends a plain text reply back to
the chat that just messaged in.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

_API_BASE = "https://api.telegram.org"
_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=10.0, pool=5.0)


class TelegramClient:
    def __init__(self, *, bot_token: str) -> None:
        self._bot_token = bot_token

    async def send_text(self, *, chat_id: str, text: str) -> bool:
        """Sends a plain text message. Returns False (logged, never raised)
        on failure — a failed outbound send must not break the webhook's own
        200 response to Telegram, or Telegram will retry-storm the same
        inbound update."""
        url = f"{_API_BASE}/bot{self._bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text}
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                response = await client.post(url, json=payload)
            if response.status_code >= 400:
                logger.warning(
                    "Telegram send failed: status=%s body=%s",
                    response.status_code,
                    response.text[:500],
                )
                return False
            return True
        except httpx.HTTPError as exc:
            logger.warning("Telegram send raised: %s", exc)
            return False
