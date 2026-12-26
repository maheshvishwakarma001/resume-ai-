from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class EnquiryCreateRequest(BaseModel):
    listing_id: uuid.UUID
    message: str = Field(..., min_length=5, max_length=2000)


class EnquiryUpdateRequest(BaseModel):
    status: Literal["open", "responded", "closed"]


class EnquiryResponse(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    recipient_id: uuid.UUID
    message: str
    status: str
    created_at: datetime
    conversation_id: uuid.UUID | None = None
