import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.applications import RentalApplication
from app.models.audit import AuditLog
from app.models.identity import User, UserProfile
from app.models.landlord import (
    DocumentRecord,
    IdentityVerification,
    LandlordBusiness,
    LandlordProfile,
    PropertyOwnershipRecord,
)
from app.models.maintenance import MaintenanceRequest
from app.models.property import Property
from app.models.tenancy import Payment, RentSchedule, Tenancy
from app.modules.auth.dependencies import require_roles
from app.modules.landlord.schemas import (
    DocumentCreateRequest,
    DocumentResponse,
    IdentityVerificationRequest,
    IdentityVerificationResponse,
    LandlordBusinessRequest,
    LandlordBusinessResponse,
    LandlordDashboardResponse,
    LandlordProfileResponse,
    LandlordProfileUpdateRequest,
    LandlordTenantDirectoryItem,
    OwnershipRecordResponse,
    OwnershipSubmissionRequest,
    ProfileChecklistItem,
)
from app.modules.properties.service import get_property_for_actor

router = APIRouter(prefix="/api/v1/landlord", tags=["Landlord Module"])


def _mask_document_number(raw: str) -> str:
    cleaned = raw.strip().replace(" ", "")
    if len(cleaned) <= 4:
        return "XXXX"
    return ("X" * (len(cleaned) - 4)) + cleaned[-4:]


def _build_profile_response(db: Session, user: User) -> LandlordProfileResponse:
    lp = db.scalar(select(LandlordProfile).where(LandlordProfile.user_id == user.id))
    latest_kyc = db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.user_id == user.id)
        .order_by(IdentityVerification.created_at.desc())
    )
    has_property = (
        db.scalar(
            select(func.count()).select_from(Property).where(Property.owner_id == user.id)
        )
        or 0
    ) > 0
    has_ownership = (
        db.scalar(
            select(func.count())
            .select_from(PropertyOwnershipRecord)
            .where(PropertyOwnershipRecord.submitted_by_id == user.id)
        )
        or 0
    ) > 0

    full_name = user.profile.full_name if user.profile else user.email
    personal_done = bool(full_name and lp and (lp.occupation or lp.communication_address))
    contact_done = bool(user.email and user.phone)
    kyc_status = latest_kyc.status if latest_kyc else "not_submitted"
    kyc_done = kyc_status in {"pending", "under_review", "verified"}

    checklist = [
        ProfileChecklistItem(key="personal", label="Personal Information", completed=personal_done),
        ProfileChecklistItem(key="contact", label="Contact Information", completed=contact_done),
        ProfileChecklistItem(key="identity", label="Identity Verification", completed=kyc_done),
        ProfileChecklistItem(key="property", label="Property Registration", completed=has_property),
        ProfileChecklistItem(key="ownership", label="Ownership Verification", completed=has_ownership),
    ]
    completed_count = sum(1 for item in checklist if item.completed)
    pct = int(round((completed_count / len(checklist)) * 100))

    return LandlordProfileResponse(
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=full_name,
        is_verified=user.is_verified,
        date_of_birth=lp.date_of_birth if lp else None,
        occupation=lp.occupation if lp else None,
        preferred_language=lp.preferred_language if lp else "English",
        bio=lp.bio if lp else None,
        alt_email=lp.alt_email if lp else None,
        alt_phone=lp.alt_phone if lp else None,
        communication_address=lp.communication_address if lp else None,
        permanent_address=lp.permanent_address if lp else None,
        identity_status=kyc_status,
        completion_percentage=pct,
        checklist=checklist,
    )


@router.get("/profile", response_model=LandlordProfileResponse)
def get_landlord_profile(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> LandlordProfileResponse:
    return _build_profile_response(db, current_user)


@router.put("/profile", response_model=LandlordProfileResponse)
def update_landlord_profile(
    payload: LandlordProfileUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> LandlordProfileResponse:
    if payload.full_name is not None:
        if current_user.profile is None:
            current_user.profile = UserProfile(full_name=payload.full_name.strip())
        else:
            current_user.profile.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip() or None

    lp = db.scalar(select(LandlordProfile).where(LandlordProfile.user_id == current_user.id))
    if lp is None:
        lp = LandlordProfile(user_id=current_user.id)
        db.add(lp)

    for field in (
        "date_of_birth",
        "occupation",
        "preferred_language",
        "bio",
        "alt_email",
        "alt_phone",
        "communication_address",
        "permanent_address",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(lp, field, val.strip() or None if field != "preferred_language" else val.strip())

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="landlord.profile_updated",
            resource_type="landlord_profile",
            resource_id=str(current_user.id),
        )
    )
    db.commit()
    db.refresh(current_user)
    return _build_profile_response(db, current_user)


@router.get("/business", response_model=LandlordBusinessResponse | None)
def get_landlord_business(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> LandlordBusinessResponse | None:
    biz = db.scalar(select(LandlordBusiness).where(LandlordBusiness.user_id == current_user.id))
    if biz is None:
        return None
    return LandlordBusinessResponse(
        id=biz.id,
        business_name=biz.business_name,
        business_type=biz.business_type,  # type: ignore[arg-type]
        gstin=biz.gstin,
        business_email=biz.business_email,
        business_phone=biz.business_phone,
        business_address=biz.business_address,
        website=biz.website,
    )


@router.put("/business", response_model=LandlordBusinessResponse)
def upsert_landlord_business(
    payload: LandlordBusinessRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> LandlordBusinessResponse:
    biz = db.scalar(select(LandlordBusiness).where(LandlordBusiness.user_id == current_user.id))
    if biz is None:
        biz = LandlordBusiness(user_id=current_user.id, business_name=payload.business_name.strip())
        db.add(biz)

    biz.business_name = payload.business_name.strip()
    biz.business_type = payload.business_type
    biz.gstin = payload.gstin.strip() if payload.gstin else None
    biz.business_email = payload.business_email.strip() if payload.business_email else None
    biz.business_phone = payload.business_phone.strip() if payload.business_phone else None
    biz.business_address = payload.business_address.strip() if payload.business_address else None
    biz.website = payload.website.strip() if payload.website else None

    db.commit()
    db.refresh(biz)
    return LandlordBusinessResponse(
        id=biz.id,
        business_name=biz.business_name,
        business_type=biz.business_type,  # type: ignore[arg-type]
        gstin=biz.gstin,
        business_email=biz.business_email,
        business_phone=biz.business_phone,
        business_address=biz.business_address,
        website=biz.website,
    )


@router.get("/verification", response_model=list[IdentityVerificationResponse])
def list_identity_verifications(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> list[IdentityVerificationResponse]:
    rows = db.scalars(
        select(IdentityVerification)
        .where(IdentityVerification.user_id == current_user.id)
        .order_by(IdentityVerification.created_at.desc())
    ).all()
    return [
        IdentityVerificationResponse(
            id=r.id,
            document_type=r.document_type,
            masked_number=r.masked_number,
            status=r.status,
            rejection_reason=r.rejection_reason,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post(
    "/verification",
    response_model=IdentityVerificationResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_identity_verification(
    payload: IdentityVerificationRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> IdentityVerificationResponse:
    record = IdentityVerification(
        user_id=current_user.id,
        document_type=payload.document_type,
        masked_number=_mask_document_number(payload.document_number),
        status="pending",
    )
    db.add(record)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="landlord.identity_verification_submitted",
            resource_type="identity_verification",
            resource_id=str(record.id),
            metadata_json={"document_type": record.document_type},
        )
    )
    db.commit()
    db.refresh(record)
    return IdentityVerificationResponse(
        id=record.id,
        document_type=record.document_type,
        masked_number=record.masked_number,
        status=record.status,
        rejection_reason=record.rejection_reason,
        created_at=record.created_at,
    )


@router.post(
    "/properties/{property_id}/ownership",
    response_model=OwnershipRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_property_ownership(
    property_id: uuid.UUID,
    payload: OwnershipSubmissionRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> OwnershipRecordResponse:
    prop = get_property_for_actor(db, property_id, current_user)
    record = PropertyOwnershipRecord(
        property_id=prop.id,
        submitted_by_id=current_user.id,
        ownership_type=payload.ownership_type,
        document_type=payload.document_type,
        reference_number=payload.reference_number.strip(),
        status="pending",
    )
    db.add(record)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="landlord.ownership_submitted",
            resource_type="property",
            resource_id=str(prop.id),
            metadata_json={"ownership_type": payload.ownership_type},
        )
    )
    db.commit()
    db.refresh(record)
    return OwnershipRecordResponse(
        id=record.id,
        property_id=record.property_id,
        ownership_type=record.ownership_type,
        document_type=record.document_type,
        reference_number=record.reference_number,
        status=record.status,
        rejection_reason=record.rejection_reason,
        created_at=record.created_at,
    )


@router.get("/properties/{property_id}/ownership", response_model=list[OwnershipRecordResponse])
def list_property_ownership(
    property_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> list[OwnershipRecordResponse]:
    prop = get_property_for_actor(db, property_id, current_user)
    rows = db.scalars(
        select(PropertyOwnershipRecord)
        .where(PropertyOwnershipRecord.property_id == prop.id)
        .order_by(PropertyOwnershipRecord.created_at.desc())
    ).all()
    return [
        OwnershipRecordResponse(
            id=r.id,
            property_id=r.property_id,
            ownership_type=r.ownership_type,
            document_type=r.document_type,
            reference_number=r.reference_number,
            status=r.status,
            rejection_reason=r.rejection_reason,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/tenants", response_model=list[LandlordTenantDirectoryItem])
def list_landlord_tenants(
    current_user: User = Depends(require_roles(UserRole.LANDLORD)),
    db: Session = Depends(get_db),
) -> list[LandlordTenantDirectoryItem]:
    tenancies = db.scalars(
        select(Tenancy)
        .where(Tenancy.landlord_id == current_user.id)
        .order_by(Tenancy.created_at.desc())
    ).all()
    result: list[LandlordTenantDirectoryItem] = []
    for t in tenancies:
        prop = db.get(Property, t.property_id)
        tenant = db.get(User, t.tenant_id)
        if not prop or not tenant:
            continue
        tenant_name = tenant.profile.full_name if tenant.profile else tenant.email
        result.append(
            LandlordTenantDirectoryItem(
                tenancy_id=t.id,
                property_id=prop.id,
                property_title=prop.title,
                tenant_id=tenant.id,
                tenant_name=tenant_name,
                tenant_email=tenant.email,
                monthly_rent_paise=t.monthly_rent_paise,
                currency=t.currency,
                start_date=t.start_date,
                end_date=t.end_date,
                tenancy_status=t.status,
            )
        )
    return result


@router.post("/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocumentCreateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    if payload.property_id is not None:
        get_property_for_actor(db, payload.property_id, current_user)
    doc = DocumentRecord(
        owner_id=current_user.id,
        property_id=payload.property_id,
        category=payload.category,
        title=payload.title.strip(),
        file_name=payload.file_name.strip(),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(doc)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="landlord.document_uploaded",
            resource_type="document",
            resource_id=str(doc.id),
        )
    )
    db.commit()
    db.refresh(doc)
    return DocumentResponse(
        id=doc.id,
        property_id=doc.property_id,
        category=doc.category,
        title=doc.title,
        file_name=doc.file_name,
        notes=doc.notes,
        created_at=doc.created_at,
    )


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    rows = db.scalars(
        select(DocumentRecord)
        .where(DocumentRecord.owner_id == current_user.id)
        .order_by(DocumentRecord.created_at.desc())
    ).all()
    return [
        DocumentResponse(
            id=d.id,
            property_id=d.property_id,
            category=d.category,
            title=d.title,
            file_name=d.file_name,
            notes=d.notes,
            created_at=d.created_at,
        )
        for d in rows
    ]


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> None:
    doc = db.get(DocumentRecord, document_id)
    if doc is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="document_not_found",
            message="Document not found",
        )
    if doc.owner_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="document_access_denied",
            message="You do not have permission to delete this document",
        )
    db.delete(doc)
    db.commit()


@router.get("/dashboard", response_model=LandlordDashboardResponse)
def get_landlord_dashboard(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> LandlordDashboardResponse:
    total_properties = int(
        db.scalar(
            select(func.count()).select_from(Property).where(Property.owner_id == current_user.id)
        )
        or 0
    )
    active_tenancies = db.scalars(
        select(Tenancy).where(
            Tenancy.landlord_id == current_user.id,
            Tenancy.status == "active",
        )
    ).all()
    occupied_property_ids = {t.property_id for t in active_tenancies}
    occupied_properties = len(occupied_property_ids)
    vacant_properties = max(0, total_properties - occupied_properties)
    active_tenants = len({t.tenant_id for t in active_tenancies})

    tenancy_ids = db.scalars(
        select(Tenancy.id).where(Tenancy.landlord_id == current_user.id)
    ).all()
    if tenancy_ids:
        monthly_rental_income_paise = int(
            db.scalar(
                select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
                    Payment.tenancy_id.in_(tenancy_ids),
                    Payment.status == "recorded",
                )
            )
            or 0
        )
        pending_payments_paise = int(
            db.scalar(
                select(func.coalesce(func.sum(RentSchedule.amount_paise), 0)).where(
                    RentSchedule.tenancy_id.in_(tenancy_ids),
                    RentSchedule.status == "pending",
                )
            )
            or 0
        )
        open_maintenance_count = int(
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
        monthly_rental_income_paise = 0
        pending_payments_paise = 0
        open_maintenance_count = 0

    pending_applications_count = int(
        db.scalar(
            select(func.count())
            .select_from(RentalApplication)
            .where(
                RentalApplication.landlord_id == current_user.id,
                RentalApplication.status.in_(["submitted", "under_review"]),
            )
        )
        or 0
    )

    return LandlordDashboardResponse(
        total_properties=total_properties,
        occupied_properties=occupied_properties,
        vacant_properties=vacant_properties,
        active_tenants=active_tenants,
        monthly_rental_income_paise=monthly_rental_income_paise,
        pending_payments_paise=pending_payments_paise,
        open_maintenance_count=open_maintenance_count,
        pending_applications_count=pending_applications_count,
    )
