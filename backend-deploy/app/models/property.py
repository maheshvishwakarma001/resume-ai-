import uuid

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Property(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Physical rental property owned by a landlord."""

    __tablename__ = "properties"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    property_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    bhk: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_sqft: Mapped[int | None] = mapped_column(Integer, nullable=True)
    furnishing: Mapped[str] = mapped_column(String(32), default="unfurnished", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True, nullable=False
    )

    address: Mapped["PropertyAddress | None"] = relationship(
        back_populates="property",
        uselist=False,
        cascade="all, delete-orphan",
    )
    listings: Mapped[list["Listing"]] = relationship(
        back_populates="property",
        cascade="all, delete-orphan",
    )


class PropertyAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Indian address details for a property."""

    __tablename__ = "property_addresses"

    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    locality: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    city: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    pincode: Mapped[str] = mapped_column(String(10), index=True, nullable=False)

    property: Mapped["Property"] = relationship(back_populates="address")


class Listing(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Marketplace listing for a property (financial amounts in integer paise)."""

    __tablename__ = "listings"

    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    headline: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    monthly_rent_paise: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    security_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    property: Mapped["Property"] = relationship(back_populates="listings")


class SavedListing(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tenant-saved listing bookmark."""

    __tablename__ = "saved_listings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    listing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
