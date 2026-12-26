from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import User
from app.models.maintenance import MaintenanceRequest
from app.models.property import Listing, Property
from app.models.tenancy import Deposit, Payment, Tenancy
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


class AnalyticsOverviewResponse(BaseModel):
    properties_count: int
    active_listings_count: int
    active_tenancies_count: int
    total_rent_collected_paise: int
    held_deposits_paise: int
    open_maintenance_count: int
    currency: str = "INR"


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    properties_count = (
        db.scalar(
            select(func.count()).select_from(Property).where(Property.owner_id == current_user.id)
        )
        or 0
    )
    active_listings_count = (
        db.scalar(
            select(func.count())
            .select_from(Listing)
            .where(Listing.created_by_id == current_user.id, Listing.status == "active")
        )
        or 0
    )

    tenancy_ids = db.scalars(
        select(Tenancy.id).where(
            or_(
                Tenancy.landlord_id == current_user.id,
                Tenancy.tenant_id == current_user.id,
            )
        )
    ).all()

    active_tenancies_count = (
        db.scalar(
            select(func.count())
            .select_from(Tenancy)
            .where(
                or_(
                    Tenancy.landlord_id == current_user.id,
                    Tenancy.tenant_id == current_user.id,
                ),
                Tenancy.status == "active",
            )
        )
        or 0
    )

    if tenancy_ids:
        total_rent_collected_paise = (
            db.scalar(
                select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                    Payment.tenancy_id.in_(tenancy_ids),
                    Payment.status == "recorded",
                )
            )
            or 0
        )
        held_deposits_paise = (
            db.scalar(
                select(func.coalesce(func.sum(Deposit.held_amount_paise), 0)).where(
                    Deposit.tenancy_id.in_(tenancy_ids),
                    Deposit.status == "held",
                )
            )
            or 0
        )
        open_maintenance_count = (
            db.scalar(
                select(func.count())
                .select_from(MaintenanceRequest)
                .where(
                    MaintenanceRequest.tenancy_id.in_(tenancy_ids),
                    MaintenanceRequest.status.in_(["open", "in_progress"]),
                )
            )
            or 0
        )
    else:
        total_rent_collected_paise = 0
        held_deposits_paise = 0
        open_maintenance_count = 0

    return AnalyticsOverviewResponse(
        properties_count=int(properties_count),
        active_listings_count=int(active_listings_count),
        active_tenancies_count=int(active_tenancies_count),
        total_rent_collected_paise=int(total_rent_collected_paise),
        held_deposits_paise=int(held_deposits_paise),
        open_maintenance_count=int(open_maintenance_count),
    )
