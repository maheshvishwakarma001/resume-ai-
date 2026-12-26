from datetime import date
import uuid

from sqlalchemy import BigInteger, Date, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class RentalApplication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Rental application submitted by a prospective tenant for a listing."""

    __tablename__ = "rental_applications"

    listing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    landlord_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    move_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    lease_months: Mapped[int] = mapped_column(Integer, default=11, nullable=False)
    occupants_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    employment_status: Mapped[str] = mapped_column(String(64), nullable=False)
    monthly_income_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    proposed_rent_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="submitted", index=True, nullable=False
    )

    reviews: Mapped[list["ApplicationReview"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
    )


class ApplicationReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Landlord/broker review decision on a rental application."""

    __tablename__ = "application_reviews"

    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rental_applications.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    application: Mapped["RentalApplication"] = relationship(back_populates="reviews")
