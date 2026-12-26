import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import AuditLog, Notification
from app.models.communication import PropertyVisit
from app.models.identity import User
from app.models.property import Listing
from app.modules.auth.dependencies import get_current_user
from app.modules.visits.schemas import (
    VisitCreateRequest,
    VisitResponse,
    VisitUpdateRequest,
)

router = APIRouter(prefix="/api/v1/visits", tags=["Visits"])


def _to_visit_response(v: PropertyVisit) -> VisitResponse:
    return VisitResponse(
        id=v.id,
        listing_id=v.listing_id,
        property_id=v.property_id,
        tenant_id=v.tenant_id,
        host_id=v.host_id,
        scheduled_at=v.scheduled_at,
        visit_type=v.visit_type,
        status=v.status,
        notes=v.notes,
        created_at=v.created_at,
    )


@router.post("", response_model=VisitResponse, status_code=status.HTTP_201_CREATED)
def request_visit(
    payload: VisitCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitResponse:
    listing = db.get(Listing, payload.listing_id)
    if listing is None or listing.status != "active":
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_available",
            message="Active listing not found",
        )
    if listing.created_by_id == current_user.id:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="cannot_visit_own_listing",
            message="You cannot schedule a tenant visit on your own listing",
        )

    visit = PropertyVisit(
        listing_id=listing.id,
        property_id=listing.property_id,
        tenant_id=current_user.id,
        host_id=listing.created_by_id,
        scheduled_at=payload.scheduled_at,
        visit_type=payload.visit_type,
        status="requested",
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(visit)
    db.flush()

    db.add(
        Notification(
            user_id=listing.created_by_id,
            title="New property visit requested",
            body=f"A visit was requested for {listing.headline}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="visits.requested",
            resource_type="property_visit",
            resource_id=str(visit.id),
        )
    )
    db.commit()
    db.refresh(visit)
    return _to_visit_response(visit)


@router.get("", response_model=list[VisitResponse])
def list_visits(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[VisitResponse]:
    rows = db.scalars(
        select(PropertyVisit)
        .where(
            or_(
                PropertyVisit.tenant_id == current_user.id,
                PropertyVisit.host_id == current_user.id,
            )
        )
        .order_by(PropertyVisit.scheduled_at.asc())
    ).all()
    return [_to_visit_response(r) for r in rows]


@router.patch("/{visit_id}", response_model=VisitResponse)
def update_visit(
    visit_id: uuid.UUID,
    payload: VisitUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VisitResponse:
    visit = db.get(PropertyVisit, visit_id)
    if visit is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="visit_not_found",
            message="Property visit not found",
        )
    if current_user.id not in {visit.tenant_id, visit.host_id}:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="visit_access_denied",
            message="You do not have access to this visit",
        )

    # Only the host can confirm or mark completed
    if payload.status in {"confirmed", "completed"} and current_user.id != visit.host_id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="host_only_action",
            message="Only the property host can confirm or complete a visit",
        )

    visit.status = payload.status
    if payload.scheduled_at is not None:
        visit.scheduled_at = payload.scheduled_at
    if payload.notes is not None:
        visit.notes = payload.notes.strip() or None

    recipient_id = visit.tenant_id if current_user.id == visit.host_id else visit.host_id
    db.add(
        Notification(
            user_id=recipient_id,
            title=f"Visit {payload.status}",
            body=f"Your property visit status was updated to {payload.status}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action=f"visits.{payload.status}",
            resource_type="property_visit",
            resource_id=str(visit.id),
        )
    )
    db.commit()
    db.refresh(visit)
    return _to_visit_response(visit)
