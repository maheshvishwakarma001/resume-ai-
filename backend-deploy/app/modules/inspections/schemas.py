from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class InspectionItemInput(BaseModel):
    room_name: str = Field(..., min_length=2, max_length=100)
    item_name: str = Field(..., min_length=2, max_length=120)
    condition: Literal["good", "fair", "damaged", "missing"]
    notes: str | None = Field(default=None, max_length=500)


class InspectionCreateRequest(BaseModel):
    tenancy_id: uuid.UUID
    inspection_type: Literal["move_in", "move_out"]
    summary: str = Field(default="", max_length=2000)
    items: list[InspectionItemInput] = Field(..., min_length=1, max_length=100)


class InspectionAcknowledgeRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


class InspectionItemResponse(InspectionItemInput):
    id: uuid.UUID


class InspectionResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    conducted_by_id: uuid.UUID
    inspection_type: str
    status: str
    summary: str
    created_at: datetime
    items: list[InspectionItemResponse]
    acknowledged_by_ids: list[uuid.UUID]
