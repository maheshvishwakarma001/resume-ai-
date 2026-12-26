from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class VisitCreateRequest(BaseModel):
    listing_id: uuid.UUID
    scheduled_at: datetime
    visit_type: Literal["in_person", "virtual"] = "in_person"
    notes: str | None = Field(default=None, max_length=1000)


class VisitUpdateRequest(BaseModel):
    status: Literal["confirmed", "rescheduled", "completed", "cancelled"]
    scheduled_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class VisitResponse(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    host_id: uuid.UUID
    scheduled_at: datetime
    visit_type: str
    status: str
    notes: str | None
    created_at: datetime
