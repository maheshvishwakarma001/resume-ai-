from datetime import datetime
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.finance import DepositTransaction
from app.models.identity import User
from app.models.tenancy import Deposit, Tenancy
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/v1/deposits", tags=["Deposits"])


class DepositTransactionResponse(BaseModel):
    id: uuid.UUID
    tx_type: str
    amount_paise: int
    currency: str
    description: str
    created_at: datetime


class DepositResponse(BaseModel):
    id: uuid.UUID
    tenancy_id: uuid.UUID
    held_amount_paise: int
    currency: str
    status: str
    transactions: list[DepositTransactionResponse]


@router.get("", response_model=list[DepositResponse])
def list_deposits(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DepositResponse]:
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

    deposits = db.scalars(
        select(Deposit).where(Deposit.tenancy_id.in_(tenancy_ids))
    ).all()

    result: list[DepositResponse] = []
    for d in deposits:
        txs = db.scalars(
            select(DepositTransaction)
            .where(DepositTransaction.deposit_id == d.id)
            .order_by(DepositTransaction.created_at.asc())
        ).all()
        result.append(
            DepositResponse(
                id=d.id,
                tenancy_id=d.tenancy_id,
                held_amount_paise=d.held_amount_paise,
                currency=d.currency,
                status=d.status,
                transactions=[
                    DepositTransactionResponse(
                        id=tx.id,
                        tx_type=tx.tx_type,
                        amount_paise=tx.amount_paise,
                        currency=tx.currency,
                        description=tx.description,
                        created_at=tx.created_at,
                    )
                    for tx in txs
                ],
            )
        )
    return result
