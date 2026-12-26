import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import AuditLog, Notification
from app.models.finance import DepositTransaction, Settlement, SettlementItem
from app.models.identity import User
from app.models.tenancy import Deposit, Tenancy
from app.modules.auth.dependencies import get_current_user
from app.modules.settlements.schemas import (
    SettlementCreateRequest,
    SettlementItemResponse,
    SettlementRespondRequest,
    SettlementResponse,
)
from app.modules.tenancies.router import get_tenancy_for_participant

router = APIRouter(prefix="/api/v1/settlements", tags=["Settlements"])


def _to_settlement_response(s: Settlement) -> SettlementResponse:
    return SettlementResponse(
        id=s.id,
        tenancy_id=s.tenancy_id,
        deposit_id=s.deposit_id,
        gross_deposit_paise=s.gross_deposit_paise,
        total_deductions_paise=s.total_deductions_paise,
        refundable_amount_paise=s.refundable_amount_paise,
        currency=s.currency,
        status=s.status,
        created_at=s.created_at,
        items=[
            SettlementItemResponse(
                id=i.id,
                title=i.title,
                category=i.category,  # type: ignore[arg-type]
                amount_paise=i.amount_paise,
                notes=i.notes,
            )
            for i in s.items
        ],
    )


@router.post("", response_model=SettlementResponse, status_code=status.HTTP_201_CREATED)
def propose_settlement(
    payload: SettlementCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettlementResponse:
    tenancy = get_tenancy_for_participant(db, payload.tenancy_id, current_user)
    if current_user.id != tenancy.landlord_id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="landlord_only_action",
            message="Only the landlord can propose a move-out deposit settlement",
        )

    deposit = db.scalar(select(Deposit).where(Deposit.tenancy_id == tenancy.id))
    if deposit is None:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="deposit_not_found",
            message="No security deposit record found for this tenancy",
        )

    existing = db.scalar(select(Settlement).where(Settlement.tenancy_id == tenancy.id))
    if existing is not None:
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            code="settlement_already_exists",
            message="A settlement already exists for this tenancy",
        )

    # Deterministic backend integer paise calculation
    total_deductions = sum(item.amount_paise for item in payload.items)
    if total_deductions > deposit.held_amount_paise:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="deductions_exceed_deposit",
            message="Total deductions cannot exceed the held security deposit",
        )
    refundable = deposit.held_amount_paise - total_deductions

    settlement = Settlement(
        tenancy_id=tenancy.id,
        deposit_id=deposit.id,
        gross_deposit_paise=deposit.held_amount_paise,
        total_deductions_paise=total_deductions,
        refundable_amount_paise=refundable,
        currency=deposit.currency,
        status="proposed",
    )
    db.add(settlement)
    db.flush()

    for item in payload.items:
        db.add(
            SettlementItem(
                settlement_id=settlement.id,
                title=item.title.strip(),
                category=item.category,
                amount_paise=item.amount_paise,
                notes=item.notes.strip() if item.notes else None,
            )
        )

    db.add(
        Notification(
            user_id=tenancy.tenant_id,
            title="Deposit settlement proposed",
            body=f"Refundable amount: INR {refundable // 100:,}. Please review and respond.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="settlements.proposed",
            resource_type="settlement",
            resource_id=str(settlement.id),
            metadata_json={
                "gross_deposit_paise": settlement.gross_deposit_paise,
                "total_deductions_paise": total_deductions,
                "refundable_amount_paise": refundable,
            },
        )
    )
    db.commit()

    loaded = db.scalar(
        select(Settlement)
        .options(joinedload(Settlement.items))
        .where(Settlement.id == settlement.id)
    )
    assert loaded is not None
    return _to_settlement_response(loaded)


@router.get("", response_model=list[SettlementResponse])
def list_settlements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SettlementResponse]:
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
            select(Settlement)
            .options(joinedload(Settlement.items))
            .where(Settlement.tenancy_id.in_(tenancy_ids))
            .order_by(Settlement.created_at.desc())
        )
        .unique()
        .all()
    )
    return [_to_settlement_response(r) for r in rows]


@router.post("/{settlement_id}/respond", response_model=SettlementResponse)
def respond_to_settlement(
    settlement_id: uuid.UUID,
    payload: SettlementRespondRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SettlementResponse:
    settlement = db.scalar(
        select(Settlement)
        .options(joinedload(Settlement.items))
        .where(Settlement.id == settlement_id)
    )
    if settlement is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="settlement_not_found",
            message="Settlement not found",
        )
    tenancy = get_tenancy_for_participant(db, settlement.tenancy_id, current_user)
    if current_user.id != tenancy.tenant_id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="tenant_only_action",
            message="Only the tenant can accept or dispute this settlement",
        )
    if settlement.status != "proposed":
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="settlement_already_resolved",
            message=f"Settlement is already {settlement.status}",
        )

    if payload.action == "accept":
        settlement.status = "settled"
        tenancy.status = "completed"
        deposit = db.get(Deposit, settlement.deposit_id)
        if deposit is not None:
            deposit.status = "settled"
            if settlement.total_deductions_paise > 0:
                db.add(
                    DepositTransaction(
                        deposit_id=deposit.id,
                        tx_type="deduction",
                        amount_paise=settlement.total_deductions_paise,
                        currency=deposit.currency,
                        description="Agreed move-out deductions",
                    )
                )
            if settlement.refundable_amount_paise > 0:
                db.add(
                    DepositTransaction(
                        deposit_id=deposit.id,
                        tx_type="refund",
                        amount_paise=settlement.refundable_amount_paise,
                        currency=deposit.currency,
                        description="Security deposit refund",
                    )
                )
    else:
        settlement.status = "disputed"

    db.add(
        Notification(
            user_id=tenancy.landlord_id,
            title=f"Settlement {settlement.status}",
            body=f"Tenant responded to the move-out settlement ({settlement.status}).",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action=f"settlements.{settlement.status}",
            resource_type="settlement",
            resource_id=str(settlement.id),
        )
    )
    db.commit()
    db.refresh(settlement)
    return _to_settlement_response(settlement)
