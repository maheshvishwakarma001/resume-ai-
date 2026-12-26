import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.modules.auth.dependencies import require_roles
from app.modules.maintenance.router import (
    add_maintenance_update,
    assign_work_order,
    create_maintenance_request,
    create_vendor,
    update_work_order,
)
from app.modules.maintenance.schemas import (
    MaintenanceRequestCreate,
    MaintenanceUpdateCreate,
    VendorCreate,
    WorkOrderCreate,
    WorkOrderUpdate,
)
from app.tests.test_tenancy_ops import _setup_active_tenancy


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_maintenance_request_vendor_and_work_order_lifecycle(db_session: Session) -> None:
    landlord, tenant, tenancy_id = _setup_active_tenancy(db_session)

    req = create_maintenance_request(
        MaintenanceRequestCreate(
            tenancy_id=tenancy_id,
            title="Kitchen sink pipe leak",
            description="Water dripping under the kitchen sink trap.",
            category="plumbing",
            priority="high",
        ),
        current_user=tenant,
        db=db_session,
    )
    assert req.status == "open"

    # Tenant cannot access landlord-only vendor/work-order guard
    guard = require_roles(UserRole.LANDLORD, UserRole.PROPERTY_MANAGER)
    with pytest.raises(AppException) as forbidden:
        guard(tenant)
    assert forbidden.value.status_code == 403

    # Landlord registers vendor & assigns work order
    vendor = create_vendor(
        VendorCreate(
            name="QuickFix Plumbing",
            category="plumbing",
            phone="+91-9876543210",
            city="Bengaluru",
        ),
        current_user=landlord,
        db=db_session,
    )
    wo = assign_work_order(
        req.id,
        WorkOrderCreate(
            vendor_id=vendor.id,
            estimated_cost_paise=150000,
            notes="Replace PVC trap",
        ),
        current_user=landlord,
        db=db_session,
    )
    assert wo.status == "assigned"

    # Tenant adds a comment update
    updated = add_maintenance_update(
        req.id,
        MaintenanceUpdateCreate(message="Plumber visited at 11 AM."),
        current_user=tenant,
        db=db_session,
    )
    assert updated.status == "in_progress"
    assert len(updated.updates) == 1

    # Landlord marks work order completed -> request resolves
    done_wo = update_work_order(
        wo.id,
        WorkOrderUpdate(status="completed", actual_cost_paise=140000),
        current_user=landlord,
        db=db_session,
    )
    assert done_wo.status == "completed"
    assert done_wo.actual_cost_paise == 140000
