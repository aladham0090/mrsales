"""Owner chat endpoints. Thin controllers only.

The store-side mirror of `chat_routes.py`: every route is scoped by
`auth.store_id`, and a customer token is rejected by `StoreAuth` before any
handler runs. `POST /owner-chat/sessions/{id}/ask` is the one route that
generates an AI reply, via `OwnerAIGateway`.

Reads are gated by `report:read` rather than a bare store session: the
assistant's whole purpose is relaying reporting figures, so it must not be
reachable by a role that cannot open the reports screen.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.ai.owner_gateway import OwnerAIGateway
from app.core.enums import ChatSessionStatus
from app.core.permissions import Permission
from app.dependencies import ClientIp, DbSession, StoreAuth, require_permission
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.schemas.owner_chat import (
    OwnerAskAgentRequest,
    OwnerAskAgentResponse,
    OwnerChatMessageResponse,
    OwnerChatSessionResponse,
    OwnerSendMessageRequest,
)
from app.services.owner_chat_service import OwnerChatService

router = APIRouter(
    prefix="/owner-chat", tags=["owner-chat"], responses=ERROR_RESPONSES
)


def get_owner_chat_service(session: DbSession) -> OwnerChatService:
    return OwnerChatService(session)


def get_owner_ai_gateway(session: DbSession) -> OwnerAIGateway:
    return OwnerAIGateway(session)


OwnerChatServiceDep = Annotated[OwnerChatService, Depends(get_owner_chat_service)]
OwnerAIGatewayDep = Annotated[OwnerAIGateway, Depends(get_owner_ai_gateway)]
ReportAuth = Annotated[StoreAuth, Depends(require_permission(Permission.REPORT_READ))]


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[OwnerChatSessionResponse],
    summary="Start a new owner chat session",
)
async def start_session(
    service: OwnerChatServiceDep, auth: ReportAuth, ip: ClientIp
) -> dict:
    session = await service.start_session(auth, ip_address=ip)
    return ok(
        OwnerChatSessionResponse.model_validate(session), message="Session started"
    )


@router.get(
    "/sessions",
    response_model=SuccessResponse[PagedResult[OwnerChatSessionResponse]],
    summary="List the caller's own owner chat sessions",
)
async def list_sessions(
    service: OwnerChatServiceDep,
    auth: ReportAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_status: ChatSessionStatus | None = None,
) -> dict:
    rows, total = await service.list_own_sessions(
        auth, limit=limit, offset=offset, status=session_status
    )
    return ok(
        PagedResult(
            items=[OwnerChatSessionResponse.model_validate(s) for s in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/sessions/{session_id}",
    response_model=SuccessResponse[OwnerChatSessionResponse],
    summary="Get one of the caller's own owner chat sessions",
    description="A stale ACTIVE session is transitioned to EXPIRED on read.",
)
async def get_session(
    session_id: UUID, service: OwnerChatServiceDep, auth: ReportAuth
) -> dict:
    session = await service.get_own_session(auth, session_id)
    return ok(OwnerChatSessionResponse.model_validate(session))


@router.post(
    "/sessions/{session_id}/end",
    response_model=SuccessResponse[None],
    summary="End the caller's own owner chat session",
)
async def end_session(
    session_id: UUID, service: OwnerChatServiceDep, auth: ReportAuth, ip: ClientIp
) -> dict:
    await service.end_own_session(auth, session_id, ip_address=ip)
    return ok(None, message="Session ended")


@router.post(
    "/sessions/{session_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[OwnerChatMessageResponse],
    summary="Send a message in the caller's own owner chat session",
)
async def send_message(
    session_id: UUID,
    payload: OwnerSendMessageRequest,
    service: OwnerChatServiceDep,
    auth: ReportAuth,
) -> dict:
    message = await service.post_owner_message(
        auth,
        session_id,
        content=payload.content,
        message_type=payload.message_type,
        audio_reference=payload.audio_reference,
    )
    return ok(OwnerChatMessageResponse.model_validate(message))


@router.get(
    "/sessions/{session_id}/messages",
    response_model=SuccessResponse[list[OwnerChatMessageResponse]],
    summary="List messages in the caller's own owner chat session",
)
async def list_messages(
    session_id: UUID,
    service: OwnerChatServiceDep,
    auth: ReportAuth,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    messages = await service.list_messages(auth, session_id, limit=limit, offset=offset)
    return ok([OwnerChatMessageResponse.model_validate(m) for m in messages])


@router.post(
    "/sessions/{session_id}/ask",
    response_model=SuccessResponse[OwnerAskAgentResponse],
    summary="Ask the store assistant a question about the store's own data",
    description=(
        "Persists the owner's message, runs the owner agent (which may call "
        "reporting tools such as sales summary, inventory status, or supplier "
        "spend), persists the reply, and returns it. The agent is read-only "
        "and every figure it quotes comes from the same services the reports "
        "screens call."
    ),
)
async def ask_agent(
    session_id: UUID,
    payload: OwnerAskAgentRequest,
    gateway: OwnerAIGatewayDep,
    auth: ReportAuth,
    ip: ClientIp,
) -> dict:
    reply = await gateway.handle_owner_message(
        auth, session_id, content=payload.content, ip_address=ip
    )
    return ok(OwnerAskAgentResponse(reply=reply))
