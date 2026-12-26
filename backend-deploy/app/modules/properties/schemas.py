from typing import Literal
import uuid
from pydantic import BaseModel, Field

FurnishingType = Literal["unfurnished", "semi_furnished", "fully_furnished"]
PropertyType = Literal["apartment", "independent_house", "villa", "studio", "pg_coliving"]


class PropertyAddressInput(BaseModel):
    line1: str = Field(..., min_length=3, max_length=255)
    locality: str = Field(..., min_length=2, max_length=120)
    city: str = Field(..., min_length=2, max_length=100)
    state: str = Field(..., min_length=2, max_length=100)
    pincode: str = Field(..., min_length=6, max_length=10)


class PropertyAddressResponse(PropertyAddressInput):
    id: uuid.UUID


class PropertyCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    property_type: PropertyType = "apartment"
    bhk: int | None = Field(default=None, ge=1, le=20)
    area_sqft: int | None = Field(default=None, ge=50, le=100000)
    furnishing: FurnishingType = "unfurnished"
    address: PropertyAddressInput


class PropertyUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    bhk: int | None = Field(default=None, ge=1, le=20)
    area_sqft: int | None = Field(default=None, ge=50, le=100000)
    furnishing: FurnishingType | None = None


class PropertyResponse(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    property_type: str
    bhk: int | None
    area_sqft: int | None
    furnishing: str
    verification_status: str
    address: PropertyAddressResponse | None
