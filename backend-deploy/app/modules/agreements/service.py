from datetime import datetime, timezone
import uuid

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog, Notification
from app.models.identity import User
from app.models.tenancy import (
    Agreement,
    AgreementApproval,
    AgreementClause,
    AgreementVersion,
    Deposit,
    Tenancy,
)
from app.modules.agreements.schemas import (
    AgreementApprovalResponse,
    AgreementClauseResponse,
    AgreementNewVersionRequest,
    AgreementResponse,
    AgreementVersionResponse,
)

STATE_COMPLIANCE_NOTES: dict[str, str] = {
    "maharashtra": (
        "Subject to Maharashtra Rent Control Act, 1999; Leave & License agreements require "
        "registration under Section 55."
    ),
    "karnataka": (
        "Subject to Karnataka Rent Act, 1999 / Transfer of Property Act; 11-month agreements "
        "should be reviewed for stamp duty compliance."
    ),
    "tamil nadu": (
        "Subject to Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants "
        "Act, 2017 (TNRRRLT); tenancy registration with the Rent Authority is required."
    ),
    "delhi": (
        "Subject to Delhi Rent Control Act / Transfer of Property Act; verify police verification "
        "and stamp duty requirements."
    ),
}


def get_state_compliance_note(state: str) -> str:
    key = state.strip().lower()
    if key in STATE_COMPLIANCE_NOTES:
        return STATE_COMPLIANCE_NOTES[key]
    return (
        f"Subject to applicable {state.strip()} rent control laws and Transfer of Property Act; "
        "Model Tenancy Act 2021 is a model framework and requires state-level verification."
    )


def _to_agreement_response(agreement: Agreement) -> AgreementResponse:
    return AgreementResponse(
        id=agreement.id,
        tenancy_id=agreement.tenancy_id,
        current_version=agreement.current_version,
        state_jurisdiction=agreement.state_jurisdiction,
        compliance_note=agreement.compliance_note,
        status=agreement.status,
        created_at=agreement.created_at,
        versions=[
            AgreementVersionResponse(
                id=v.id,
                version_number=v.version_number,
                created_by_id=v.created_by_id,
                summary=v.summary,
                created_at=v.created_at,
                clauses=[
                    AgreementClauseResponse(
                        id=c.id,
                        clause_order=c.clause_order,
                        title=c.title,
                        body=c.body,
                    )
                    for c in v.clauses
                ],
                approvals=[
                    AgreementApprovalResponse(
                        id=a.id,
                        user_id=a.user_id,
                        role=a.role,
                        approved_at=a.approved_at,
                    )
                    for a in v.approvals
                ],
            )
            for v in agreement.versions
        ],
    )


def create_initial_agreement_for_tenancy(
    db: Session,
    tenancy: Tenancy,
    landlord_id: uuid.UUID,
    state_jurisdiction: str,
) -> Agreement:
    """Create Agreement v1 with standard Indian rental clauses upon application approval."""
    agreement = Agreement(
        tenancy_id=tenancy.id,
        current_version=1,
        state_jurisdiction=state_jurisdiction,
        compliance_note=get_state_compliance_note(state_jurisdiction),
        status="pending_approval",
    )
    db.add(agreement)
    db.flush()

    v1 = AgreementVersion(
        agreement_id=agreement.id,
        version_number=1,
        created_by_id=landlord_id,
        summary="Initial draft generated from approved rental application",
    )
    db.add(v1)
    db.flush()

    rent_inr = tenancy.monthly_rent_paise // 100
    deposit_inr = tenancy.security_deposit_paise // 100
    default_clauses = [
        (
            "Rent & Payment Schedule",
            f"Monthly rent is INR {rent_inr:,} ({tenancy.currency}), payable on or before the 5th of each calendar month.",
        ),
        (
            "Security Deposit",
            f"Tenant shall maintain a refundable security deposit of INR {deposit_inr:,} ({tenancy.currency}), settled at move-out after documented inspection.",
        ),
        (
            "Term & Notice Period",
            f"Tenancy runs from {tenancy.start_date.isoformat()} to {tenancy.end_date.isoformat()} with a standard 1-month written notice period.",
        ),
        (
            "Maintenance & Inspections",
            "Move-in and move-out condition inspections will be recorded in RentSafe; routine wear and tear is excluded from deductions.",
        ),
    ]
    for idx, (title, body) in enumerate(default_clauses, start=1):
        db.add(
            AgreementClause(
                version_id=v1.id,
                clause_order=idx,
                title=title,
                body=body,
            )
        )
    return agreement


def _load_agreement_for_participant(
    db: Session, agreement_id: uuid.UUID, actor: User
) -> tuple[Agreement, Tenancy]:
    stmt = (
        select(Agreement)
        .options(
            joinedload(Agreement.versions).joinedload(AgreementVersion.clauses),
            joinedload(Agreement.versions).joinedload(AgreementVersion.approvals),
        )
        .where(Agreement.id == agreement_id)
    )
    agreement = db.scalar(stmt)
    if agreement is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="agreement_not_found",
            message="Agreement not found",
        )
    tenancy = db.get(Tenancy, agreement.tenancy_id)
    if tenancy is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="tenancy_not_found",
            message="Associated tenancy not found",
        )
    if actor.id not in {tenancy.landlord_id, tenancy.tenant_id} and actor.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="agreement_access_denied",
            message="You do not have access to this agreement",
        )
    return agreement, tenancy


def list_my_agreements(db: Session, actor: User) -> list[AgreementResponse]:
    tenancy_ids = db.scalars(
        select(Tenancy.id).where(
            or_(Tenancy.landlord_id == actor.id, Tenancy.tenant_id == actor.id)
        )
    ).all()
    if not tenancy_ids:
        return []
    stmt = (
        select(Agreement)
        .options(
            joinedload(Agreement.versions).joinedload(AgreementVersion.clauses),
            joinedload(Agreement.versions).joinedload(AgreementVersion.approvals),
        )
        .where(Agreement.tenancy_id.in_(tenancy_ids))
        .order_by(Agreement.created_at.desc())
    )
    rows = db.scalars(stmt).unique().all()
    return [_to_agreement_response(a) for a in rows]


def get_agreement_detail(
    db: Session, agreement_id: uuid.UUID, actor: User
) -> AgreementResponse:
    agreement, _ = _load_agreement_for_participant(db, agreement_id, actor)
    return _to_agreement_response(agreement)


def add_agreement_version(
    db: Session,
    agreement_id: uuid.UUID,
    actor: User,
    payload: AgreementNewVersionRequest,
) -> AgreementResponse:
    agreement, tenancy = _load_agreement_for_participant(db, agreement_id, actor)
    if actor.id != tenancy.landlord_id and actor.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="landlord_only_action",
            message="Only the landlord can publish a new agreement version",
        )
    if agreement.status == "executed":
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="agreement_already_executed",
            message="Cannot add a version to an already executed agreement",
        )

    next_num = agreement.current_version + 1
    new_version = AgreementVersion(
        agreement_id=agreement.id,
        version_number=next_num,
        created_by_id=actor.id,
        summary=payload.summary.strip(),
    )
    db.add(new_version)
    db.flush()

    for idx, clause in enumerate(payload.clauses, start=1):
        db.add(
            AgreementClause(
                version_id=new_version.id,
                clause_order=idx,
                title=clause.title.strip(),
                body=clause.body.strip(),
            )
        )

    agreement.current_version = next_num
    agreement.status = "pending_approval"

    db.add(
        Notification(
            user_id=tenancy.tenant_id,
            title=f"Agreement updated to v{next_num}",
            body=f"A new version (v{next_num}) of your rental agreement is ready for review.",
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="agreements.version_created",
            resource_type="agreement",
            resource_id=str(agreement.id),
            metadata_json={"version_number": next_num},
        )
    )
    db.commit()
    return get_agreement_detail(db, agreement.id, actor)


def approve_current_agreement_version(
    db: Session, agreement_id: uuid.UUID, actor: User
) -> AgreementResponse:
    agreement, tenancy = _load_agreement_for_participant(db, agreement_id, actor)
    if actor.id not in {tenancy.landlord_id, tenancy.tenant_id}:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="party_only_action",
            message="Only the landlord or tenant can approve this agreement",
        )

    current_v = next(
        (v for v in agreement.versions if v.version_number == agreement.current_version),
        None,
    )
    if current_v is None:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="missing_agreement_version",
            message="Current agreement version not found",
        )

    party_role = "landlord" if actor.id == tenancy.landlord_id else "tenant"
    already_approved = any(a.user_id == actor.id for a in current_v.approvals)
    if not already_approved:
        db.add(
            AgreementApproval(
                version_id=current_v.id,
                user_id=actor.id,
                role=party_role,
                approved_at=datetime.now(timezone.utc),
            )
        )
        db.flush()

    db.refresh(current_v)
    approved_roles = {a.role for a in current_v.approvals}
    if {"landlord", "tenant"}.issubset(approved_roles):
        agreement.status = "executed"
        tenancy.status = "active"
        existing_deposit = db.scalar(
            select(Deposit).where(Deposit.tenancy_id == tenancy.id)
        )
        if existing_deposit is None:
            db.add(
                Deposit(
                    tenancy_id=tenancy.id,
                    held_amount_paise=tenancy.security_deposit_paise,
                    currency=tenancy.currency,
                    status="held",
                )
            )
        for uid in (tenancy.landlord_id, tenancy.tenant_id):
            db.add(
                Notification(
                    user_id=uid,
                    title="Rental agreement executed",
                    body="Both parties approved the agreement. Your tenancy is now active.",
                )
            )

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="agreements.approved",
            resource_type="agreement",
            resource_id=str(agreement.id),
            metadata_json={
                "version_number": current_v.version_number,
                "party_role": party_role,
                "agreement_status": agreement.status,
            },
        )
    )
    db.commit()
    return get_agreement_detail(db, agreement.id, actor)
