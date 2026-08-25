"""Owner chat session/message API contracts.

Mirrors `app/schemas/chat.py`, with `store_id`/`store_user_id` in place of
`customer_id` and no `selected_store_id`: an owner's store is fixed by their
token, never chosen mid-conversation.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ChatSessionStatus, MessageType, SenderType


class OwnerChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    store_user_id: uuid.UUID
    status: ChatSessionStatus
    started_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    ended_at: datetime | None
    ai_message_count: int


class OwnerChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    sender_type: SenderType
    message_type: MessageType
    content: str
    audio_reference: str | None
    created_at: datetime


class OwnerSendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=8000)
    message_type: MessageType = MessageType.TEXT
    audio_reference: str | None = Field(default=None, max_length=1024)


class OwnerAskAgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=4000)


class OwnerAskAgentResponse(BaseModel):
    reply: str
