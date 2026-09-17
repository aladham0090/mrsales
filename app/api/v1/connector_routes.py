"""Connector endpoints (V1.0.0.7 round 2, Enhance.txt item 7). Thin
controllers only.

Two audiences: the store-side settings (owner toggles a platform on/off,
same shape as `/delivery/settings`) and the n8n-facing webhook. See
`app/schemas/connector.py` and `app/services/connector_service.py` for the
full contract and this round's scope note.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.core.config import settings
from app.core.entitlements import StoreFeature
from app.core.exceptions import UnauthorizedException
from app.core.permissions import Permission
from app.dependencies import DbSession, StoreAuth, require_permission_and_paid_feature
from app.schemas.common import ERROR_RESPONSES, SuccessResponse, ok
from app.schemas.connector import (
    ConnectorInboundRequest,
    ConnectorInboundResponse,
    ConnectorSettingsRequest,
    ConnectorSettingsResponse,
)
from app.services.connector_service import ConnectorService

router = APIRouter(prefix="/connectors", tags=["connectors"], responses=ERROR_RESPONSES)


def get_connector_service(session: DbSession) -> ConnectorService:
    return ConnectorService(session)


ConnectorServiceDep = Annotated[ConnectorService, Depends(get_connector_service)]


# --- store-side settings ----------------------------------------------------


@router.get(
    "/settings",
    response_model=SuccessResponse[ConnectorSettingsResponse],
    summary="Get the caller's store connector toggles",
)
async def get_connector_settings(
    service: ConnectorServiceDep,
    auth: Annotated[
        StoreAuth,
        Depends(
            require_permission_and_paid_feature(
                Permission.CONNECTOR_MANAGE, StoreFeature.CONNECTORS
            )
        ),
    ],
) -> dict:
    row = await service.get_settings(auth)
    return ok(ConnectorSettingsResponse.model_validate(row))


@router.put(
    "/settings",
    response_model=SuccessResponse[ConnectorSettingsResponse],
    summary="Update the caller's store connector toggles",
)
async def update_connector_settings(
    payload: ConnectorSettingsRequest,
    service: ConnectorServiceDep,
    auth: Annotated[
        StoreAuth,
        Depends(
            require_permission_and_paid_feature(
                Permission.CONNECTOR_MANAGE, StoreFeature.CONNECTORS
            )
        ),
    ],
) -> dict:
    values = payload.model_dump(exclude_unset=True)
    row = await service.update_settings(auth, values)
    return ok(
        ConnectorSettingsResponse.model_validate(row), message="Connectors updated"
    )


# --- n8n-facing webhook ------------------------------------------------------


@router.post(
    "/inbound",
    response_model=SuccessResponse[ConnectorInboundResponse],
    summary="Inbound message from an external n8n workflow",
    description=(
        "Called by the owner's n8n workflow, never by the app. n8n "
        "translates a platform-specific webhook (WhatsApp Business API, "
        "etc.) into this shape, and translates the response back into "
        "whatever that platform's send-message API needs. Requires the "
        "`X-Connector-Webhook-Secret` header to match `CONNECTOR_WEBHOOK_SECRET`."
    ),
)
async def connector_inbound(
    payload: ConnectorInboundRequest,
    service: ConnectorServiceDep,
    x_connector_webhook_secret: Annotated[str | None, Header()] = None,
) -> dict:
    if (
        settings.connector_webhook_secret is None
        or x_connector_webhook_secret != settings.connector_webhook_secret
    ):
        raise UnauthorizedException(
            "Invalid or missing connector webhook secret",
            error_code="CONNECTOR_WEBHOOK_UNAUTHORIZED",
        )
    result = await service.handle_inbound(payload)
    return ok(result)
