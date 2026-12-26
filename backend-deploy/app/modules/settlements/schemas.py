from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class SettlementItemInput(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category: Literal["damage", "unpaid_rent", "cleaning", "other"] = "damage"
    amount_paise: int = Field(..., ge=0)
    notes: str | None = Field(default=None, max_length=500)


class SettlementCreateRequest(BaseModel):
    tenancy_id: uuid.UUID
    items: list[SettlementItemInput] = Field(default_factory=list, max_length=50)


class SettlementRespondRequest(BaseModel):
    action: Literal["accept", "dispute"]


class SettlementItemResponse(SettlementItemInput):
    id: uuid.UUID


class SettlementResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    deposit_id: uuid.UUID
    gross_deposit_paise: int
    total_deductions_paise: int
    refundable_amount_paise: int
    currency: str
    status: str
    created_at: datetime
    items: list[SettlementItemResponse]
