from typing import Literal
import uuid
from pydantic import BaseModel, Field

ListingStatus = Literal["draft", "active", "paused", "archived", "flagged"]


class ListingCreateRequest(BaseModel):
    property_id: uuid.UUID
    headline: str = Field(..., min_length=5, max_length=200)
    description: str = Field(default="", max_length=4000)
    monthly_rent_paise: int = Field(..., gt=0)
    security_deposit_paise: int = Field(..., ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    status: Literal["draft", "active"] = "active"


class ListingUpdateRequest(BaseModel):
    headline: str | None = Field(default=None, min_length=5, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    monthly_rent_paise: int | None = Field(default=None, gt=0)
    security_deposit_paise: int | None = Field(default=None, ge=0)
    status: Literal["draft", "active", "paused", "archived"] | None = None


class ListingModerationRequest(BaseModel):
    status: Literal["active", "flagged", "archived"]
    reason: str | None = Field(default=None, max_length=500)


class ListingPropertyInfo(BaseModel):
    id: uuid.UUID
    title: str
    property_type: str
    bhk: int | None
    area_sqft: int | None
    furnishing: str
    city: str | None
    locality: str | None
    state: str | None
    pincode: str | None


class ListingResponse(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID
    created_by_id: uuid.UUID
    headline: str
    description: str
    monthly_rent_paise: int
    security_deposit_paise: int
    currency: str
    status: str
    is_featured: bool
    property: ListingPropertyInfo


class ListingListResponse(BaseModel):
    items: list[ListingResponse]
    total: int
    page: int
    page_size: int
