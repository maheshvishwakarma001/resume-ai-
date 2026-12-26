from datetime import date, datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field


class LandlordProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=20)
    date_of_birth: str | None = Field(default=None, max_length=20)
    occupation: str | None = Field(default=None, max_length=120)
    preferred_language: str | None = Field(default=None, max_length=64)
    bio: str | None = Field(default=None, max_length=1000)
    alt_email: str | None = Field(default=None, max_length=255)
    alt_phone: str | None = Field(default=None, max_length=20)
    communication_address: str | None = Field(default=None, max_length=500)
    permanent_address: str | None = Field(default=None, max_length=500)


class ProfileChecklistItem(BaseModel):
    key: str
    label: str
    completed: bool
    optional: bool = False


class LandlordProfileResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    phone: str | None
    full_name: str
    is_verified: bool
    date_of_birth: str | None
    occupation: str | None
    preferred_language: str
    bio: str | None
    alt_email: str | None
    alt_phone: str | None
    communication_address: str | None
    permanent_address: str | None
    identity_status: str
    completion_percentage: int
    checklist: list[ProfileChecklistItem]


class LandlordBusinessRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=200)
    business_type: Literal[
        "individual_owner",
        "property_management_company",
        "real_estate_business",
        "joint_ownership",
        "authorized_property_manager",
    ] = "individual_owner"
    gstin: str | None = Field(default=None, max_length=32)
    business_email: str | None = Field(default=None, max_length=255)
    business_phone: str | None = Field(default=None, max_length=20)
    business_address: str | None = Field(default=None, max_length=500)
    website: str | None = Field(default=None, max_length=255)


class LandlordBusinessResponse(LandlordBusinessRequest):
    id: uuid.UUID


class IdentityVerificationRequest(BaseModel):
    document_type: Literal["aadhaar", "pan", "passport", "driving_licence", "voter_id"]
    document_number: str = Field(..., min_length=4, max_length=64)


class IdentityVerificationResponse(BaseModel):
    id: uuid.UUID
    document_type: str
    masked_number: str
    status: str
    rejection_reason: str | None
    created_at: datetime


class OwnershipSubmissionRequest(BaseModel):
    ownership_type: Literal[
        "sole_ownership",
        "joint_ownership",
        "authorized_property_management",
        "legal_representative",
    ]
    document_type: Literal[
        "sale_deed",
        "property_record",
        "property_tax_receipt",
        "authorization_letter",
        "power_of_attorney",
    ]
    reference_number: str = Field(..., min_length=3, max_length=120)


class OwnershipRecordResponse(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID
    ownership_type: str
    document_type: str
    reference_number: str
    status: str
    rejection_reason: str | None
    created_at: datetime


class DocumentCreateRequest(BaseModel):
    property_id: uuid.UUID | None = None
    category: Literal["identity", "property", "rental", "business"]
    title: str = Field(..., min_length=2, max_length=200)
    file_name: str = Field(..., min_length=2, max_length=255)
    notes: str | None = Field(default=None, max_length=1000)


class DocumentResponse(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID | None
    category: str
    title: str
    file_name: str
    notes: str | None
    created_at: datetime


class LandlordTenantDirectoryItem(BaseModel):
    tenancy_id: uuid.UUID
    property_id: uuid.UUID
    property_title: str
    tenant_id: uuid.UUID
    tenant_name: str
    tenant_email: str
    monthly_rent_paise: int
    currency: str
    start_date: date
    end_date: date
    tenancy_status: str


class LandlordDashboardResponse(BaseModel):
    total_properties: int
    occupied_properties: int
    vacant_properties: int
    active_tenants: int
    monthly_rental_income_paise: int
    pending_payments_paise: int
    open_maintenance_count: int
    pending_applications_count: int
    currency: str = "INR"
