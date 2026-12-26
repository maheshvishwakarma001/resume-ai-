from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog, Notification
from app.models.identity import User
from app.models.inspections import (
    Inspection,
    InspectionAcknowledgement,
    InspectionItem,
)
from app.models.tenancy import Tenancy
from app.modules.auth.dependencies import get_current_user
from app.modules.inspections.schemas import (
    InspectionAcknowledgeRequest,
    InspectionCreateRequest,
    InspectionItemResponse,
    InspectionResponse,
)
from app.modules.tenancies.router import get_tenancy_for_participant

router = APIRouter(prefix="/api/v1/inspections", tags=["Inspections"])


def _to_inspection_response(insp: Inspection) -> InspectionResponse:
    return InspectionResponse(
        id=insp.id,
        tenancy_id=insp.tenancy_id,
        conducted_by_id=insp.conducted_by_id,
        inspection_type=insp.inspection_type,
        status=insp.status,
        summary=insp.summary,
        created_at=insp.created_at,
        items=[
            InspectionItemResponse(
                id=i.id,
                room_name=i.room_name,
                item_name=i.item_name,
                condition=i.condition,  # type: ignore[arg-type]
                notes=i.notes,
            )
            for i in insp.items
        ],
        acknowledged_by_ids=[a.user_id for a in insp.acknowledgements],
    )


@router.post("", response_model=InspectionResponse, status_code=status.HTTP_201_CREATED)
def create_inspection(
    payload: InspectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InspectionResponse:
    tenancy = get_tenancy_for_participant(db, payload.tenancy_id, current_user)
    if (
        current_user.id != tenancy.landlord_id
        and current_user.role not in {UserRole.PROPERTY_MANAGER.value, UserRole.ADMIN.value}
    ):
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="inspection_create_forbidden",
            message="Only the landlord or property manager can submit an inspection",
        )

    insp = Inspection(
        tenancy_id=tenancy.id,
        conducted_by_id=current_user.id,
        inspection_type=payload.inspection_type,
        status="submitted",
        summary=payload.summary.strip(),
    )
    db.add(insp)
    db.flush()

    for item in payload.items:
        db.add(
            InspectionItem(
                inspection_id=insp.id,
                room_name=item.room_name.strip(),
                item_name=item.item_name.strip(),
                condition=item.condition,
                notes=item.notes.strip() if item.notes else None,
            )
        )

    db.add(
        Notification(
            user_id=tenancy.tenant_id,
            title=f"{payload.inspection_type.replace('_', ' ').title()} inspection ready",
            body="Please review and acknowledge the property condition inspection.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action=f"inspections.{payload.inspection_type}.created",
            resource_type="inspection",
            resource_id=str(insp.id),
        )
    )
    db.commit()

    loaded = db.scalar(
        select(Inspection)
        .options(
            joinedload(Inspection.items),
            joinedload(Inspection.acknowledgements),
        )
        .where(Inspection.id == insp.id)
    )
    assert loaded is not None
    return _to_inspection_response(loaded)


@router.get("", response_model=list[InspectionResponse])
def list_inspections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InspectionResponse]:
    tenancy_ids = db.scalars(
        select(Tenancy.id).where(
            or_(
                Tenancy.landlord_id == current_user.id,
                Tenancy.tenant_id == current_user.id,
            )
        )
    ).all()
    if not tenancy_ids:
        return []
    rows = (
        db.scalars(
            select(Inspection)
            .options(
                joinedload(Inspection.items),
                joinedload(Inspection.acknowledgements),
            )
            .where(Inspection.tenancy_id.in_(tenancy_ids))
            .order_by(Inspection.created_at.desc())
        )
        .unique()
        .all()
    )
    return [_to_inspection_response(r) for r in rows]


@router.post("/{inspection_id}/acknowledge", response_model=InspectionResponse)
def acknowledge_inspection(
    inspection_id: uuid.UUID,
    payload: InspectionAcknowledgeRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InspectionResponse:
    insp = db.scalar(
        select(Inspection)
        .options(
            joinedload(Inspection.items),
            joinedload(Inspection.acknowledgements),
        )
        .where(Inspection.id == inspection_id)
    )
    if insp is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="inspection_not_found",
            message="Inspection not found",
        )
    tenancy = get_tenancy_for_participant(db, insp.tenancy_id, current_user)
    if current_user.id != tenancy.tenant_id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="tenant_only_acknowledgement",
            message="Only the tenant can acknowledge this inspection",
        )

    if not any(a.user_id == current_user.id for a in insp.acknowledgements):
        db.add(
            InspectionAcknowledgement(
                inspection_id=insp.id,
                user_id=current_user.id,
                acknowledged_at=datetime.now(timezone.utc),
                notes=payload.notes.strip() if payload and payload.notes else None,
            )
        )
    insp.status = "acknowledged"
    db.add(
        Notification(
            user_id=tenancy.landlord_id,
            title="Inspection acknowledged",
            body=f"Tenant acknowledged the {insp.inspection_type.replace('_', ' ')} inspection.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="inspections.acknowledged",
            resource_type="inspection",
            resource_id=str(insp.id),
        )
    )
    db.commit()
    db.refresh(insp)
    return _to_inspection_response(insp)
