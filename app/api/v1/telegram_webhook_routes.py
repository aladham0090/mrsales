"""Telegram Bot API webhook (WhatsApp/Telegram connector round).

Telegram has no separate verification handshake the way Meta does: the
store owner registers this route's URL (with their bot token embedded in
the path) directly with Telegram via a one-time `setWebhook` call, and
Telegram then POSTs every update here. The bot token in the path IS the
authentication — it is exactly as secret as `whatsapp_access_token`, and
resolving the store by it is the same trust model as the WhatsApp
`phone_number_id` lookup.

Telegram also expects a fast 200 OK regardless of what happened inside (a
non-2xx makes it retry the same update), so every branch below returns 200
and logs/no-ops on anything unresolved.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response

from app.dependencies import DbSession
from app.repositories.connector_repository import ConnectorRepository
from app.services.connector_chat_service import ConnectorChatService
from app.services.telegram_client import TelegramClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks/telegram", tags=["webhooks"])


@router.post("/{bot_token}", summary="Inbound Telegram update")
async def receive_telegram_update(
    bot_token: str, update: dict, session: DbSession
) -> Response:
    connectors = ConnectorRepository(session)
    settings_row = await connectors.get_by_telegram_bot_token(bot_token)
    if settings_row is None:
        logger.info("Telegram update for unknown/disabled bot token")
        return Response(status_code=200)

    message = update.get("message") or update.get("edited_message")
    if not message:
        return Response(status_code=200)

    chat_id = message.get("chat", {}).get("id")
    text = message.get("text")
    if chat_id is None or not text:
        return Response(status_code=200)

    sender = message.get("from", {})
    display_name = " ".join(
        part
        for part in (sender.get("first_name"), sender.get("last_name"))
        if part
    ).strip() or None

    chat_service = ConnectorChatService(session)
    result = await chat_service.handle_message(
        connector_identity=f"telegram:{chat_id}",
        display_name=display_name,
        message_text=text,
    )

    client = TelegramClient(bot_token=bot_token)
    await client.send_text(chat_id=str(chat_id), text=result.reply.text)
    return Response(status_code=200)
