"""WhatsApp Cloud API webhook (WhatsApp/Telegram connector round).

Two responsibilities, both unauthenticated by JWT (Meta calls this route
directly, never a logged-in user):

* `GET` — Meta's one-time webhook verification handshake. Meta calls this
  when the store owner configures the webhook URL in their Meta Business
  dashboard, presenting the `whatsapp_verify_token` the owner set via
  `PUT /connectors/settings`. We can only check it once we know which
  store it's for, so the store's connector settings row must already carry
  a matching `whatsapp_verify_token` before the owner clicks "Verify" on
  Meta's side.
* `POST` — an inbound message. Resolved to a store by `phone_number_id`
  (Meta's own id for the receiving number, not the human phone number),
  checked against that store's `whatsapp_enabled` toggle, then handed to
  `ConnectorChatService` — the same sales-agent pipeline a logged-in
  customer uses — and the reply is sent back out via `WhatsAppClient`.

Meta always expects a fast 200 OK regardless of what happened inside (a
non-2xx makes Meta retry-storm the same webhook), so every branch below
returns 200 and logs/no-ops on anything unresolved.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response

from app.dependencies import DbSession
from app.repositories.connector_repository import ConnectorRepository
from app.services.connector_chat_service import ConnectorChatService
from app.services.whatsapp_client import WhatsAppClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks/whatsapp", tags=["webhooks"])


@router.get("", summary="Meta webhook verification handshake")
async def verify_whatsapp_webhook(
    session: DbSession,
    hub_mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    hub_verify_token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    hub_challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
) -> Response:
    if hub_mode != "subscribe" or not hub_verify_token or not hub_challenge:
        return Response(status_code=403)

    connectors = ConnectorRepository(session)
    matched = await connectors.get_by_whatsapp_verify_token(hub_verify_token)
    if matched is None:
        return Response(status_code=403)
    return Response(content=hub_challenge, media_type="text/plain")


@router.post("", summary="Inbound WhatsApp message")
async def receive_whatsapp_message(request: Request, session: DbSession) -> Response:
    payload = await request.json()
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            await _handle_change(session, change.get("value", {}))
    # Always 200: Meta retries on anything else.
    return Response(status_code=200)


async def _handle_change(session: DbSession, value: dict[str, Any]) -> None:
    phone_number_id = value.get("metadata", {}).get("phone_number_id")
    messages = value.get("messages", [])
    if not phone_number_id or not messages:
        return

    connectors = ConnectorRepository(session)
    settings_row = await connectors.get_by_whatsapp_phone_number_id(phone_number_id)
    if settings_row is None or not settings_row.whatsapp_access_token:
        logger.info(
            "WhatsApp message for unconfigured/disabled phone_number_id=%s",
            phone_number_id,
        )
        return

    contacts = {c.get("wa_id"): c for c in value.get("contacts", [])}

    for message in messages:
        if message.get("type") != "text":
            continue
        sender_wa_id = message.get("from")
        text = message.get("text", {}).get("body")
        if not sender_wa_id or not text:
            continue
        display_name = (
            contacts.get(sender_wa_id, {}).get("profile", {}).get("name")
        )

        chat_service = ConnectorChatService(session)
        result = await chat_service.handle_message(
            connector_identity=f"whatsapp:{sender_wa_id}",
            display_name=display_name,
            message_text=text,
        )

        client = WhatsAppClient(
            access_token=settings_row.whatsapp_access_token,
            phone_number_id=phone_number_id,
        )
        await client.send_text(to=sender_wa_id, text=result.reply.text)
