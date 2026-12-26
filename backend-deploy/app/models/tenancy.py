from datetime import date, datetime
import uuid

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Tenancy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Active or historical tenancy lifecycle record."""

    __tablename__ = "tenancies"

    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    landlord_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    monthly_rent_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    security_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)


class Agreement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rental agreement metadata and state-specific compliance reference."""

    __tablename__ = "agreements"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    state_jurisdiction: Mapped[str] = mapped_column(String(100), nullable=False)
    compliance_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True, nullable=False)

    versions: Mapped[list["AgreementVersion"]] = relationship(
        back_populates="agreement",
        cascade="all, delete-orphan",
        order_by="AgreementVersion.version_number.asc()",
    )


class AgreementVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable version snapshot of a rental agreement."""

    __tablename__ = "agreement_versions"

    agreement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agreements.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    agreement: Mapped["Agreement"] = relationship(back_populates="versions")
    clauses: Mapped[list["AgreementClause"]] = relationship(
        back_populates="version",
        cascade="all, delete-orphan",
        order_by="AgreementClause.clause_order.asc()",
    )
    approvals: Mapped[list["AgreementApproval"]] = relationship(
        back_populates="version",
        cascade="all, delete-orphan",
    )


class AgreementClause(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual clause within an agreement version."""

    __tablename__ = "agreement_clauses"

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agreement_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    clause_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    version: Mapped["AgreementVersion"] = relationship(back_populates="clauses")


class AgreementApproval(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Party approval record for a specific agreement version."""

    __tablename__ = "agreement_approvals"

    version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agreement_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    version: Mapped["AgreementVersion"] = relationship(back_populates="approvals")


class RentSchedule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Monthly rent obligation for a tenancy (integer paise)."""

    __tablename__ = "rent_schedules"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    due_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recorded financial payment with idempotency key (integer paise)."""

    __tablename__ = "payments"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    payer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="recorded", index=True, nullable=False)


class Deposit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Security deposit ledger record (integer paise)."""

    __tablename__ = "deposits"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    held_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="held", index=True, nullable=False)
