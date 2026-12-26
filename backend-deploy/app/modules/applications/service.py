from datetime import timedelta
import uuid

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.applications import ApplicationReview, RentalApplication
from app.models.audit import AuditLog, Notification
from app.models.identity import User
from app.models.property import Listing, Property
from app.models.tenancy import Tenancy
from app.modules.agreements.service import create_initial_agreement_for_tenancy
from app.modules.applications.schemas import (
    ApplicationCreateRequest,
    ApplicationResponse,
    ApplicationReviewRequest,
)


def _to_application_response(
    app_row: RentalApplication,
    tenancy_id: uuid.UUID | None = None,
    agreement_id: uuid.UUID | None = None,
) -> ApplicationResponse:
    return ApplicationResponse(
        id=app_row.id,
        listing_id=app_row.listing_id,
        property_id=app_row.property_id,
        tenant_id=app_row.tenant_id,
        landlord_id=app_row.landlord_id,
        move_in_date=app_row.move_in_date,
        lease_months=app_row.lease_months,
        occupants_count=app_row.occupants_count,
        employment_status=app_row.employment_status,
        monthly_income_paise=app_row.monthly_income_paise,
        proposed_rent_paise=app_row.proposed_rent_paise,
        currency=app_row.currency,
        notes=app_row.notes,
        status=app_row.status,
        created_at=app_row.created_at,
        tenancy_id=tenancy_id,
        agreement_id=agreement_id,
    )


def submit_application(
    db: Session, tenant: User, payload: ApplicationCreateRequest
) -> ApplicationResponse:
    listing = db.scalar(
        select(Listing)
        .options(joinedload(Listing.property))
        .where(Listing.id == payload.listing_id)
    )
    if listing is None or listing.status != "active":
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_available",
            message="Active listing not found",
        )
    if listing.property.owner_id == tenant.id:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="cannot_apply_own_property",
            message="You cannot submit a rental application on your own property",
        )

    existing = db.scalar(
        select(RentalApplication).where(
            RentalApplication.listing_id == listing.id,
            RentalApplication.tenant_id == tenant.id,
            RentalApplication.status.in_(["submitted", "under_review", "approved"]),
        )
    )
    if existing is not None:
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            code="application_already_exists",
            message="You already have an active application for this listing",
        )

    application = RentalApplication(
        listing_id=listing.id,
        property_id=listing.property_id,
        tenant_id=tenant.id,
        landlord_id=listing.property.owner_id,
        move_in_date=payload.move_in_date,
        lease_months=payload.lease_months,
        occupants_count=payload.occupants_count,
        employment_status=payload.employment_status.strip(),
        monthly_income_paise=payload.monthly_income_paise,
        proposed_rent_paise=payload.proposed_rent_paise or listing.monthly_rent_paise,
        currency=listing.currency,
        notes=payload.notes.strip() if payload.notes else None,
        status="submitted",
    )
    db.add(application)
    db.flush()

    db.add(
        Notification(
            user_id=listing.property.owner_id,
            title="New rental application",
            body=f"A new rental application was submitted for {listing.headline}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=tenant.id,
            action="applications.submitted",
            resource_type="rental_application",
            resource_id=str(application.id),
        )
    )
    db.commit()
    db.refresh(application)
    return _to_application_response(application)


def list_applications(db: Session, actor: User) -> list[ApplicationResponse]:
    rows = db.scalars(
        select(RentalApplication)
        .where(
            or_(
                RentalApplication.tenant_id == actor.id,
                RentalApplication.landlord_id == actor.id,
            )
        )
        .order_by(RentalApplication.created_at.desc())
    ).all()
    return [_to_application_response(r) for r in rows]


def review_application(
    db: Session,
    application_id: uuid.UUID,
    reviewer: User,
    payload: ApplicationReviewRequest,
) -> ApplicationResponse:
    application = db.get(RentalApplication, application_id)
    if application is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="application_not_found",
            message="Rental application not found",
        )
    if reviewer.id != application.landlord_id and reviewer.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="application_review_forbidden",
            message="Only the property landlord can review this application",
        )
    if application.status in {"approved", "rejected", "withdrawn"}:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="application_already_finalized",
            message=f"Application is already {application.status}",
        )

    application.status = payload.decision
    db.add(
        ApplicationReview(
            application_id=application.id,
            reviewer_id=reviewer.id,
            decision=payload.decision,
            notes=payload.notes.strip() if payload.notes else None,
        )
    )

    tenancy_id: uuid.UUID | None = None
    agreement_id: uuid.UUID | None = None

    if payload.decision == "approved":
        listing = db.get(Listing, application.listing_id)
        prop = db.scalar(
            select(Property)
            .options(joinedload(Property.address))
            .where(Property.id == application.property_id)
        )
        state_name = prop.address.state if prop and prop.address else "India"
        end_date = application.move_in_date + timedelta(days=30 * application.lease_months)

        tenancy = Tenancy(
            property_id=application.property_id,
            landlord_id=application.landlord_id,
            tenant_id=application.tenant_id,
            start_date=application.move_in_date,
            end_date=end_date,
            monthly_rent_paise=application.proposed_rent_paise,
            security_deposit_paise=listing.security_deposit_paise if listing else 0,
            currency=application.currency,
            status="pending_agreement",
        )
        db.add(tenancy)
        db.flush()

        agreement = create_initial_agreement_for_tenancy(
            db=db,
            tenancy=tenancy,
            landlord_id=application.landlord_id,
            state_jurisdiction=state_name,
        )
        tenancy_id = tenancy.id
        agreement_id = agreement.id

    db.add(
        Notification(
            user_id=application.tenant_id,
            title=f"Application {payload.decision}",
            body=(
                "Your rental application was approved and an agreement draft is ready."
                if payload.decision == "approved"
                else "Your rental application was not approved."
            ),
        )
    )
    db.add(
        AuditLog(
            actor_id=reviewer.id,
            action=f"applications.{payload.decision}",
            resource_type="rental_application",
            resource_id=str(application.id),
            metadata_json={
                "tenancy_id": str(tenancy_id) if tenancy_id else None,
                "agreement_id": str(agreement_id) if agreement_id else None,
            },
        )
    )
    db.commit()
    db.refresh(application)
    return _to_application_response(application, tenancy_id=tenancy_id, agreement_id=agreement_id)


def withdraw_application(
    db: Session, application_id: uuid.UUID, tenant: User
) -> ApplicationResponse:
    application = db.get(RentalApplication, application_id)
    if application is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="application_not_found",
            message="Rental application not found",
        )
    if application.tenant_id != tenant.id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="application_access_denied",
            message="You can only withdraw your own application",
        )
    if application.status not in {"submitted", "under_review"}:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="cannot_withdraw",
            message=f"Cannot withdraw an application that is {application.status}",
        )

    application.status = "withdrawn"
    db.add(
        AuditLog(
            actor_id=tenant.id,
            action="applications.withdrawn",
            resource_type="rental_application",
            resource_id=str(application.id),
        )
    )
    db.commit()
    db.refresh(application)
    return _to_application_response(application)
