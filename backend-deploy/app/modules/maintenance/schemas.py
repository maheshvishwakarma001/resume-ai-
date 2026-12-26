from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field

MaintenanceCategory = Literal[
    "plumbing", "electrical", "appliances", "carpentry", "painting", "other"
]
MaintenancePriority = Literal["low", "medium", "high", "urgent"]
MaintenanceStatus = Literal["open", "in_progress", "resolved", "closed"]
WorkOrderStatus = Literal["assigned", "in_progress", "completed", "cancelled"]


class MaintenanceRequestCreate(BaseModel):
    tenancy_id: uuid.UUID
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=3000)
    category: MaintenanceCategory = "other"
    priority: MaintenancePriority = "medium"


class MaintenanceUpdateCreate(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)
    status: MaintenanceStatus | None = None


class VendorCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    category: MaintenanceCategory = "other"
    phone: str = Field(..., min_length=6, max_length=20)
    city: str | None = Field(default=None, max_length=100)


class WorkOrderCreate(BaseModel):
    vendor_id: uuid.UUID
    estimated_cost_paise: int = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=1000)


class WorkOrderUpdate(BaseModel):
    status: WorkOrderStatus
    actual_cost_paise: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=1000)


class MaintenanceUpdateResponse(BaseModel):
    id: uuid.UUID
    author_id: uuid.UUID
    message: str
    status_snapshot: str
    created_at: datetime


class WorkOrderResponse(BaseModel):
    id: uuid.UUID
    request_id: uuid.UUID
    vendor_id: uuid.UUID
    estimated_cost_paise: int
    actual_cost_paise: int | None
    currency: str
    status: str
    notes: str | None
    created_at: datetime


class MaintenanceRequestResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    property_id: uuid.UUID
    reported_by_id: uuid.UUID
    title: str
    description: str
    category: str
    priority: str
    status: str
    created_at: datetime
    updates: list[MaintenanceUpdateResponse]
    work_orders: list[WorkOrderResponse]


class VendorResponse(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    category: str
    phone: str
    city: str | None
    created_at: datetime
