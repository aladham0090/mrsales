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


class ProductCard(BaseModel):
    """One product surfaced in a chat reply, for the client's product cards
    (Section 24's "may summarise this data in words but must never invent or
    recompute it" — every field here comes straight from a real tool result
    or `PricingService.preview_best_discount`, never from the model)."""

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    price: str
    discounted_price: str | None = None
    currency: str


class AskAgentResponse(BaseModel):
    reply: str
    #: Up to 4 product cards from this turn's product search, only present
    #: when the agent actually looked products up.
    products: list[ProductCard] | None = None
