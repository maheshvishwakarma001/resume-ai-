from datetime import date, datetime
import uuid
from pydantic import BaseModel, Field


class GenerateScheduleRequest(BaseModel):
    tenancy_id: uuid.UUID
    months: int = Field(default=3, ge=1, le=24)


class RentScheduleResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    due_date: date
    amount_paise: int
    currency: str
    status: str


class PaymentCreateRequest(BaseModel):
    tenancy_id: uuid.UUID
    schedule_id: uuid.UUID | None = None
    amount_paise: int = Field(..., gt=0)
    idempotency_key: str = Field(..., min_length=8, max_length=128)


class PaymentResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    payer_id: uuid.UUID
    amount_paise: int
    currency: str
    idempotency_key: str
    status: str
    created_at: datetime
