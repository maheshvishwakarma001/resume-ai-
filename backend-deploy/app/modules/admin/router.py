from datetime import datetime
import uuid
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.property import Listing, Property
from app.models.tenancy import Tenancy
from app.modules.auth.dependencies import require_roles

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])


class AdminOverviewResponse(BaseModel):
    users_count: int
    properties_count: int
    active_listings_count: int
    tenancies_count: int
    audit_logs_count: int


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    metadata_json: dict | None
    created_at: datetime


@router.get("/overview", response_model=AdminOverviewResponse)
def admin_overview(
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    return AdminOverviewResponse(
        users_count=int(db.scalar(select(func.count()).select_from(User)) or 0),
        properties_count=int(db.scalar(select(func.count()).select_from(Property)) or 0),
        active_listings_count=int(
            db.scalar(
                select(func.count()).select_from(Listing).where(Listing.status == "active")
            )
            or 0
        ),
        tenancies_count=int(db.scalar(select(func.count()).select_from(Tenancy)) or 0),
        audit_logs_count=int(db.scalar(select(func.count()).select_from(AuditLog)) or 0),
    )


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    rows = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return [
        AuditLogResponse(
            id=r.id,
            actor_id=r.actor_id,
            action=r.action,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            metadata_json=r.metadata_json,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/users/{user_id}/verify")
def verify_user_account(
    user_id: uuid.UUID,
    verified: bool = True,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="user_not_found",
            message="User not found",
        )
    user.is_verified = verified
    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action="admin.user_verified",
            resource_type="user",
            resource_id=str(user.id),
            metadata_json={"is_verified": verified},
        )
    )
    db.commit()
    return {"user_id": str(user.id), "is_verified": user.is_verified}
