"""Chat session endpoints (Sections 14, 15, 23). Thin controllers only.

Customer-facing only: every route is scoped by `auth.customer_id`.
`POST /chat/sessions/{id}/ask` is the one route that generates an AI reply,
via `AIGateway` — everything else here only manages the session/message log.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.ai.gateway import AIGateway
from app.core.enums import ChatSessionStatus
from app.dependencies import ClientIp, CustomerAuth, DbSession
from app.schemas.chat import (
    AskAgentRequest,
    AskAgentResponse,
    ChatMessageResponse,
    ChatSessionResponse,
    SelectStoreRequest,
    SendMessageRequest,
)
from app.schemas.common import ERROR_RESPONSES, PagedResult, SuccessResponse, ok
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"], responses=ERROR_RESPONSES)


def get_chat_service(session: DbSession) -> ChatService:
    return ChatService(session)


def get_ai_gateway(session: DbSession) -> AIGateway:
    return AIGateway(session)


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
AIGatewayDep = Annotated[AIGateway, Depends(get_ai_gateway)]


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ChatSessionResponse],
    summary="Start a new chat session",
)
async def start_session(
    service: ChatServiceDep, auth: CustomerAuth, ip: ClientIp
) -> dict:
    session = await service.start_session(auth, ip_address=ip)
    return ok(ChatSessionResponse.model_validate(session), message="Session started")


@router.get(
    "/sessions",
    response_model=SuccessResponse[PagedResult[ChatSessionResponse]],
    summary="List the caller's own chat sessions",
)
async def list_sessions(
    service: ChatServiceDep,
    auth: CustomerAuth,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session_status: ChatSessionStatus | None = None,
) -> dict:
    rows, total = await service.list_own_sessions(
        auth, limit=limit, offset=offset, status=session_status
    )
    return ok(
        PagedResult(
            items=[ChatSessionResponse.model_validate(s) for s in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/sessions/{session_id}",
    response_model=SuccessResponse[ChatSessionResponse],
    summary="Get one of the caller's own chat sessions",
    description="A stale ACTIVE session is transitioned to EXPIRED on read.",
)
async def get_session(
    session_id: UUID, service: ChatServiceDep, auth: CustomerAuth
) -> dict:
    session = await service.get_own_session(auth, session_id)
    return ok(ChatSessionResponse.model_validate(session))


@router.post(
    "/sessions/{session_id}/end",
    response_model=SuccessResponse[None],
    summary="End the caller's own chat session",
)
async def end_session(
    session_id: UUID, service: ChatServiceDep, auth: CustomerAuth, ip: ClientIp
) -> dict:
    await service.end_own_session(auth, session_id, ip_address=ip)
    return ok(None, message="Session ended")


@router.put(
    "/sessions/{session_id}/store",
    response_model=SuccessResponse[None],
    summary="Select (or clear) which store the session is shopping in",
)
async def select_store(
    session_id: UUID,
    payload: SelectStoreRequest,
    service: ChatServiceDep,
    auth: CustomerAuth,
) -> dict:
    await service.select_store(auth, session_id, payload.store_id)
    return ok(None, message="Store selected")


@router.post(
    "/sessions/{session_id}/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ChatMessageResponse],
    summary="Send a message in the caller's own session",
    description=(
        "Rejected with a business error if the session has expired or is no "
        "longer active. Slides the session's inactivity window forward."
    ),
)
async def send_message(
    session_id: UUID,
    payload: SendMessageRequest,
    service: ChatServiceDep,
    auth: CustomerAuth,
) -> dict:
    message = await service.post_customer_message(
        auth,
        session_id,
        content=payload.content,
        message_type=payload.message_type,
        audio_reference=payload.audio_reference,
    )
    return ok(ChatMessageResponse.model_validate(message))


@router.get(
    "/sessions/{session_id}/messages",
    response_model=SuccessResponse[list[ChatMessageResponse]],
    summary="List messages in the caller's own session",
)
async def list_messages(
    session_id: UUID,
    service: ChatServiceDep,
    auth: CustomerAuth,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    messages = await service.list_messages(
        auth, session_id, limit=limit, offset=offset
    )
    return ok([ChatMessageResponse.model_validate(m) for m in messages])


@router.post(
    "/sessions/{session_id}/ask",
    response_model=SuccessResponse[AskAgentResponse],
    summary="Send a message and get the AI shopping assistant's reply",
    description=(
        "Persists the customer's message, runs the sales agent (which may "
        "call tools such as searching products or pricing a cart), persists "
        "the agent's reply, and returns it. Subject to per-customer and "
        "per-session AI rate limits (Section 42)."
    ),
)
async def ask_agent(
    session_id: UUID,
    payload: AskAgentRequest,
    gateway: AIGatewayDep,
    auth: CustomerAuth,
    ip: ClientIp,
) -> dict:
    reply = await gateway.handle_customer_message(
        auth, session_id, content=payload.content, ip_address=ip
    )
    return ok(
        AskAgentResponse(
            reply=reply.text,
            products=reply.products or None,
        )
    )
