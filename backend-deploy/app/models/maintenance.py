import uuid

from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class MaintenanceRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Maintenance issue reported for an active tenancy."""

    __tablename__ = "maintenance_requests"

    tenancy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenancies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("properties.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    reported_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="other", index=True, nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="medium", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", index=True, nullable=False)

    updates: Mapped[list["MaintenanceUpdate"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="MaintenanceUpdate.created_at.asc()",
    )
    work_orders: Mapped[list["WorkOrder"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
    )


class MaintenanceUpdate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Activity log / comment on a maintenance request."""

    __tablename__ = "maintenance_updates"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_requests.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)

    request: Mapped["MaintenanceRequest"] = relationship(back_populates="updates")


class Vendor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Service vendor registered by a landlord or property manager."""

    __tablename__ = "vendors"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)


class WorkOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Assigned vendor work order with integer paise cost tracking."""

    __tablename__ = "work_orders"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("maintenance_requests.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vendors.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    estimated_cost_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    actual_cost_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="assigned", index=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    request: Mapped["MaintenanceRequest"] = relationship(back_populates="work_orders")
