import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import User
from app.modules.agreements.schemas import AgreementNewVersionRequest, AgreementResponse
from app.modules.agreements.service import (
    add_agreement_version,
    approve_current_agreement_version,
    get_agreement_detail,
    list_my_agreements,
)
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/v1/agreements", tags=["Agreements"])


@router.get("", response_model=list[AgreementResponse])
def list_agreements_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AgreementResponse]:
    return list_my_agreements(db=db, actor=current_user)


@router.get("/{agreement_id}", response_model=AgreementResponse)
def get_agreement_endpoint(
    agreement_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgreementResponse:
    return get_agreement_detail(db=db, agreement_id=agreement_id, actor=current_user)


@router.post("/{agreement_id}/versions", response_model=AgreementResponse)
def create_agreement_version_endpoint(
    agreement_id: uuid.UUID,
    payload: AgreementNewVersionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgreementResponse:
    return add_agreement_version(
        db=db, agreement_id=agreement_id, actor=current_user, payload=payload
    )


@router.post("/{agreement_id}/approve", response_model=AgreementResponse)
def approve_agreement_endpoint(
    agreement_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgreementResponse:
    return approve_current_agreement_version(
        db=db, agreement_id=agreement_id, actor=current_user
    )
