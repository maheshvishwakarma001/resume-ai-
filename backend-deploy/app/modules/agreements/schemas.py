from datetime import datetime
import uuid
from pydantic import BaseModel, Field


class ClauseInput(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    body: str = Field(..., min_length=5, max_length=4000)


class AgreementClauseResponse(BaseModel):
    id: uuid.UUID
    clause_order: int
    title: str
    body: str


class AgreementApprovalResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: str
    approved_at: datetime


class AgreementVersionResponse(BaseModel):
    id: uuid.UUID
    version_number: int
    created_by_id: uuid.UUID
    summary: str
    created_at: datetime
    clauses: list[AgreementClauseResponse]
    approvals: list[AgreementApprovalResponse]


class AgreementResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    current_version: int
    state_jurisdiction: str
    compliance_note: str
    status: str
    created_at: datetime
    versions: list[AgreementVersionResponse]


class AgreementNewVersionRequest(BaseModel):
    summary: str = Field(..., min_length=3, max_length=255)
    clauses: list[ClauseInput] = Field(..., min_length=1, max_length=50)
