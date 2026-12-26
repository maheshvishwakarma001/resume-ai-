import uuid

from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class DepositTransaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable ledger entry for security deposit holds, deductions, and refunds."""

    __tablename__ = "deposit_transactions"

    deposit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("deposits.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    tx_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)


class Settlement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Move-out deposit settlement proposal and final resolution (integer paise)."""

    __tablename__ = "settlements"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    deposit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("deposits.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    gross_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_deductions_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    refundable_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="proposed", index=True, nullable=False)

    items: Mapped[list["SettlementItem"]] = relationship(
        back_populates="settlement",
        cascade="all, delete-orphan",
    )


class SettlementItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Itemized deduction line item within a move-out settlement."""

    __tablename__ = "settlement_items"

    settlement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("settlements.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    settlement: Mapped["Settlement"] = relationship(back_populates="items")
