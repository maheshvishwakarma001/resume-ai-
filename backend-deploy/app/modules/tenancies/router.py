import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.identity import User
from app.models.tenancy import Tenancy
from app.modules.auth.dependencies import get_current_user
from app.modules.tenancies.schemas import TenancyResponse

router = APIRouter(prefix="/api/v1/tenancies", tags=["Tenancies"])


def get_tenancy_for_participant(
    db: Session, tenancy_id: uuid.UUID, actor: User
) -> Tenancy:
    tenancy = db.get(Tenancy, tenancy_id)
    if tenancy is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="tenancy_not_found",
            message="Tenancy not found",
        )
    if (
        actor.id not in {tenancy.landlord_id, tenancy.tenant_id}
        and actor.role not in {UserRole.ADMIN.value, UserRole.PROPERTY_MANAGER.value}
    ):
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="tenancy_access_denied",
            message="You do not have access to this tenancy",
        )
    return tenancy


@router.get("", response_model=list[TenancyResponse])
def list_tenancies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TenancyResponse]:
    rows = db.scalars(
        select(Tenancy)
        .where(
            or_(
                Tenancy.landlord_id == current_user.id,
                Tenancy.tenant_id == current_user.id,
            )
        )
        .order_by(Tenancy.created_at.desc())
    ).all()
    return [
        TenancyResponse(
            id=t.id,
            property_id=t.property_id,
            landlord_id=t.landlord_id,
            tenant_id=t.tenant_id,
            start_date=t.start_date,
            end_date=t.end_date,
            monthly_rent_paise=t.monthly_rent_paise,
            security_deposit_paise=t.security_deposit_paise,
            currency=t.currency,
            status=t.status,
            created_at=t.created_at,
        )
        for t in rows
    ]


@router.get("/{tenancy_id}", response_model=TenancyResponse)
def get_tenancy(
    tenancy_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenancyResponse:
    t = get_tenancy_for_participant(db, tenancy_id, current_user)
    return TenancyResponse(
        id=t.id,
        property_id=t.property_id,
        landlord_id=t.landlord_id,
        tenant_id=t.tenant_id,
        start_date=t.start_date,
        end_date=t.end_date,
        monthly_rent_paise=t.monthly_rent_paise,
        security_deposit_paise=t.security_deposit_paise,
        currency=t.currency,
        status=t.status,
        created_at=t.created_at,
    )
