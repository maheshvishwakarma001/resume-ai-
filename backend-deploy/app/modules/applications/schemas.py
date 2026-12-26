from datetime import date, datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class ApplicationCreateRequest(BaseModel):
    listing_id: uuid.UUID
    move_in_date: date
    lease_months: int = Field(default=11, ge=1, le=60)
    occupants_count: int = Field(default=1, ge=1, le=20)
    employment_status: str = Field(..., min_length=2, max_length=64)
    monthly_income_paise: int = Field(..., ge=0)
    proposed_rent_paise: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=2000)


class ApplicationReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str | None = Field(default=None, max_length=1000)


class ApplicationResponse(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    landlord_id: uuid.UUID
    move_in_date: date
    lease_months: int
    occupants_count: int
    employment_status: str
    monthly_income_paise: int
    proposed_rent_paise: int
    currency: str
    notes: str | None
    status: str
    created_at: datetime
    tenancy_id: uuid.UUID | None = None
    agreement_id: uuid.UUID | None = None
