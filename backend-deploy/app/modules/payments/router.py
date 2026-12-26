from datetime import timedelta
import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import AuditLog, Notification
from app.models.identity import User
from app.models.tenancy import Payment, RentSchedule, Tenancy
from app.modules.auth.dependencies import get_current_user
from app.modules.payments.schemas import (
    GenerateScheduleRequest,
    PaymentCreateRequest,
    PaymentResponse,
    RentScheduleResponse,
)
from app.modules.tenancies.router import get_tenancy_for_participant

router = APIRouter(prefix="/api/v1/payments", tags=["Payments & Rent"])


@router.post(
    "/schedules/generate",
    response_model=list[RentScheduleResponse],
    status_code=status.HTTP_201_CREATED,
)
def generate_rent_schedules(
    payload: GenerateScheduleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RentScheduleResponse]:
    tenancy = get_tenancy_for_participant(db, payload.tenancy_id, current_user)
    if current_user.id != tenancy.landlord_id:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="landlord_only_action",
            message="Only the landlord can generate rent schedules",
        )

    existing_dates = set(
        db.scalars(
            select(RentSchedule.due_date).where(RentSchedule.tenancy_id == tenancy.id)
        ).all()
    )
    for m in range(payload.months):
        due = tenancy.start_date + timedelta(days=30 * m)
        if due not in existing_dates:
            db.add(
                RentSchedule(
                    tenancy_id=tenancy.id,
                    due_date=due,
                    amount_paise=tenancy.monthly_rent_paise,
                    currency=tenancy.currency,
                    status="pending",
                )
            )
    db.commit()

    rows = db.scalars(
        select(RentSchedule)
        .where(RentSchedule.tenancy_id == tenancy.id)
        .order_by(RentSchedule.due_date.asc())
    ).all()
    return [
        RentScheduleResponse(
            id=r.id,
            tenancy_id=r.tenancy_id,
            due_date=r.due_date,
            amount_paise=r.amount_paise,
            currency=r.currency,
            status=r.status,
        )
        for r in rows
    ]


@router.get("/schedules", response_model=list[RentScheduleResponse])
def list_rent_schedules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RentScheduleResponse]:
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
    rows = db.scalars(
        select(RentSchedule)
        .where(RentSchedule.tenancy_id.in_(tenancy_ids))
        .order_by(RentSchedule.due_date.asc())
    ).all()
    return [
        RentScheduleResponse(
            id=r.id,
            tenancy_id=r.tenancy_id,
            due_date=r.due_date,
            amount_paise=r.amount_paise,
            currency=r.currency,
            status=r.status,
        )
        for r in rows
    ]


@router.post("", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: PaymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentResponse:
    tenancy = get_tenancy_for_participant(db, payload.tenancy_id, current_user)

    # Idempotency check
    existing = db.scalar(
        select(Payment).where(Payment.idempotency_key == payload.idempotency_key)
    )
    if existing is not None:
        if existing.tenancy_id != tenancy.id or existing.payer_id != current_user.id:
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                code="idempotency_key_conflict",
                message="Idempotency key already used for another transaction",
            )
        return PaymentResponse(
            id=existing.id,
            tenancy_id=existing.tenancy_id,
            payer_id=existing.payer_id,
            amount_paise=existing.amount_paise,
            currency=existing.currency,
            idempotency_key=existing.idempotency_key,
            status=existing.status,
            created_at=existing.created_at,
        )

    payment = Payment(
        tenancy_id=tenancy.id,
        payer_id=current_user.id,
        amount_paise=payload.amount_paise,
        currency=tenancy.currency,
        idempotency_key=payload.idempotency_key,
        status="recorded",
    )
    db.add(payment)
    db.flush()

    if payload.schedule_id is not None:
        schedule = db.get(RentSchedule, payload.schedule_id)
        if schedule is not None and schedule.tenancy_id == tenancy.id:
            schedule.status = "paid"

    recipient_id = (
        tenancy.landlord_id if current_user.id == tenancy.tenant_id else tenancy.tenant_id
    )
    db.add(
        Notification(
            user_id=recipient_id,
            title="Rent payment recorded",
            body=f"Payment of INR {payload.amount_paise // 100:,} has been recorded.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="payments.recorded",
            resource_type="payment",
            resource_id=str(payment.id),
            metadata_json={"amount_paise": payment.amount_paise, "currency": payment.currency},
        )
    )
    db.commit()
    db.refresh(payment)
    return PaymentResponse(
        id=payment.id,
        tenancy_id=payment.tenancy_id,
        payer_id=payment.payer_id,
        amount_paise=payment.amount_paise,
        currency=payment.currency,
        idempotency_key=payment.idempotency_key,
        status=payment.status,
        created_at=payment.created_at,
    )


@router.get("", response_model=list[PaymentResponse])
def list_payments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentResponse]:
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
    rows = db.scalars(
        select(Payment)
        .where(Payment.tenancy_id.in_(tenancy_ids))
        .order_by(Payment.created_at.desc())
    ).all()
    return [
        PaymentResponse(
            id=p.id,
            tenancy_id=p.tenancy_id,
            payer_id=p.payer_id,
            amount_paise=p.amount_paise,
            currency=p.currency,
            idempotency_key=p.idempotency_key,
            status=p.status,
            created_at=p.created_at,
        )
        for p in rows
    ]
