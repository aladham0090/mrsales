"""Chat session/message API contracts — Sections 14, 15."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ChatSessionStatus, MessageType, SenderType


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    status: ChatSessionStatus
    started_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    ended_at: datetime | None
    selected_store_id: uuid.UUID | None
    ai_message_count: int


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    sender_type: SenderType
    message_type: MessageType
    content: str
    audio_reference: str | None
    created_at: datetime


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=8000)
    message_type: MessageType = MessageType.TEXT
    audio_reference: str | None = Field(default=None, max_length=1024)


class SelectStoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_id: uuid.UUID | None = None


class AskAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=4000)


class AskAgentResponse(BaseModel):
    reply: str
