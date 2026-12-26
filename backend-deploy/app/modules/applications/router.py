import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import User
from app.modules.applications.schemas import (
    ApplicationCreateRequest,
    ApplicationResponse,
    ApplicationReviewRequest,
)
from app.modules.applications.service import (
    list_applications,
    review_application,
    submit_application,
    withdraw_application,
)
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/v1/applications", tags=["Applications"])


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def submit_application_endpoint(
    payload: ApplicationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return submit_application(db=db, tenant=current_user, payload=payload)


@router.get("", response_model=list[ApplicationResponse])
def list_applications_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    return list_applications(db=db, actor=current_user)


@router.post("/{application_id}/review", response_model=ApplicationResponse)
def review_application_endpoint(
    application_id: uuid.UUID,
    payload: ApplicationReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return review_application(
        db=db, application_id=application_id, reviewer=current_user, payload=payload
    )


@router.post("/{application_id}/withdraw", response_model=ApplicationResponse)
def withdraw_application_endpoint(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    return withdraw_application(db=db, application_id=application_id, tenant=current_user)
