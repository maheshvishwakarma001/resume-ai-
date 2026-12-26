from datetime import datetime
import uuid
from pydantic import BaseModel, Field


class MessageCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    body: str
    created_at: datetime


class ConversationResponse(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID | None
    subject: str
    created_at: datetime
