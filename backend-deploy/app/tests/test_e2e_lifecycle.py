from datetime import date, datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.models.identity import User
from app.modules.admin.router import admin_overview, list_audit_logs
from app.modules.agreements.service import approve_current_agreement_version
from app.modules.analytics.router import get_analytics_overview
from app.modules.applications.schemas import ApplicationCreateRequest, ApplicationReviewRequest
from app.modules.applications.service import review_application, submit_application
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user
from app.modules.enquiries.router import create_enquiry
from app.modules.enquiries.schemas import EnquiryCreateRequest
from app.modules.inspections.router import acknowledge_inspection, create_inspection
from app.modules.inspections.schemas import InspectionCreateRequest, InspectionItemInput
from app.modules.listings.schemas import ListingCreateRequest
from app.modules.listings.service import create_listing, search_active_listings
from app.modules.maintenance.router import (
    assign_work_order,
    create_maintenance_request,
    create_vendor,
    update_work_order,
)
from app.modules.maintenance.schemas import (
    MaintenanceRequestCreate,
    VendorCreate,
    WorkOrderCreate,
    WorkOrderUpdate,
)
from app.modules.payments.router import generate_rent_schedules, record_payment
from app.modules.payments.schemas import GenerateScheduleRequest, PaymentCreateRequest
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property
from app.modules.settlements.router import propose_settlement, respond_to_settlement
from app.modules.settlements.schemas import (
    SettlementCreateRequest,
    SettlementItemInput,
    SettlementRespondRequest,
)
from app.modules.visits.router import request_visit, update_visit
from app.modules.visits.schemas import VisitCreateRequest, VisitUpdateRequest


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


def test_full_indian_rental_lifecycle_end_to_end(db_session: Session) -> None:
    # 1. Registration (Landlord, Tenant, Admin)
    l_tok = register_user(
        db_session,
        RegisterRequest(
            email="e2e_landlord@rentsafe.in",
            password="StrongPassword#123",
            full_name="Vikram Rao",
            role="landlord",
            city="Pune",
            state="Maharashtra",
        ),
    )
    t_tok = register_user(
        db_session,
        RegisterRequest(
            email="e2e_tenant@rentsafe.in",
            password="StrongPassword#123",
            full_name="Ananya Nair",
            role="tenant",
            city="Pune",
            state="Maharashtra",
        ),
    )
    admin = User(
        email="e2e_admin@rentsafe.in",
        password_hash=hash_password("AdminPass#123"),
        role=UserRole.ADMIN.value,
        is_active=True,
        is_verified=True,
    )
    db_session.add(admin)
    db_session.commit()

    landlord = db_session.get(User, l_tok.user.id)
    tenant = db_session.get(User, t_tok.user.id)
    assert landlord and tenant

    # 2. Property & Listing creation
    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="Koregaon Park 2BHK",
            property_type="apartment",
            bhk=2,
            area_sqft=1250,
            furnishing="fully_furnished",
            address=PropertyAddressInput(
                line1="Lane 7",
                locality="Koregaon Park",
                city="Pune",
                state="Maharashtra",
                pincode="411001",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="Furnished 2BHK in Koregaon Park",
            monthly_rent_paise=4500000,
            security_deposit_paise=15000000,
            status="active",
        ),
    )

    # 3. Discovery
    search = search_active_listings(db_session, city="Pune", bhk=2)
    assert search.total == 1

    # 4. Enquiry & Visit
    enquiry = create_enquiry(
        EnquiryCreateRequest(listing_id=listing.id, message="Is parking included?"),
        current_user=tenant,
        db=db_session,
    )
    assert enquiry.conversation_id is not None

    visit = request_visit(
        VisitCreateRequest(
            listing_id=listing.id,
            scheduled_at=datetime.now(timezone.utc) + timedelta(days=1),
            visit_type="in_person",
        ),
        current_user=tenant,
        db=db_session,
    )
    update_visit(visit.id, VisitUpdateRequest(status="confirmed"), current_user=landlord, db=db_session)

    # 5. Application & Agreement Execution -> Active Tenancy
    application = submit_application(
        db_session,
        tenant,
        ApplicationCreateRequest(
            listing_id=listing.id,
            move_in_date=date.today(),
            lease_months=11,
            occupants_count=2,
            employment_status="Salaried",
            monthly_income_paise=18000000,
        ),
    )
    approved = review_application(
        db_session,
        application.id,
        landlord,
        ApplicationReviewRequest(decision="approved"),
    )
    assert approved.agreement_id and approved.tenancy_id
    approve_current_agreement_version(db_session, approved.agreement_id, landlord)
    executed = approve_current_agreement_version(db_session, approved.agreement_id, tenant)
    assert executed.status == "executed"

    # 6. Move-in Inspection
    move_in = create_inspection(
        InspectionCreateRequest(
            tenancy_id=approved.tenancy_id,
            inspection_type="move_in",
            summary="All rooms verified",
            items=[
                InspectionItemInput(room_name="Bedroom", item_name="Wardrobe", condition="good")
            ],
        ),
        current_user=landlord,
        db=db_session,
    )
    acknowledge_inspection(move_in.id, current_user=tenant, db=db_session)

    # 7. Rent Schedule & Payment
    schedules = generate_rent_schedules(
        GenerateScheduleRequest(tenancy_id=approved.tenancy_id, months=1),
        current_user=landlord,
        db=db_session,
    )
    record_payment(
        PaymentCreateRequest(
            tenancy_id=approved.tenancy_id,
            schedule_id=schedules[0].id,
            amount_paise=4500000,
            idempotency_key="e2e-rent-payment-1",
        ),
        current_user=tenant,
        db=db_session,
    )

    # 8. Maintenance
    maint = create_maintenance_request(
        MaintenanceRequestCreate(
            tenancy_id=approved.tenancy_id,
            title="AC servicing",
            description="Split AC cooling low",
            category="appliances",
            priority="medium",
        ),
        current_user=tenant,
        db=db_session,
    )
    vendor = create_vendor(
        VendorCreate(name="CoolAir Services", category="appliances", phone="9988776655"),
        current_user=landlord,
        db=db_session,
    )
    wo = assign_work_order(
        maint.id,
        WorkOrderCreate(vendor_id=vendor.id, estimated_cost_paise=120000),
        current_user=landlord,
        db=db_session,
    )
    update_work_order(
        wo.id,
        WorkOrderUpdate(status="completed", actual_cost_paise=120000),
        current_user=landlord,
        db=db_session,
    )

    # 9. Move-out Inspection & Deposit Settlement
    move_out = create_inspection(
        InspectionCreateRequest(
            tenancy_id=approved.tenancy_id,
            inspection_type="move_out",
            summary="Minor repainting",
            items=[
                InspectionItemInput(room_name="Living Room", item_name="Wall", condition="fair")
            ],
        ),
        current_user=landlord,
        db=db_session,
    )
    acknowledge_inspection(move_out.id, current_user=tenant, db=db_session)

    settlement = propose_settlement(
        SettlementCreateRequest(
            tenancy_id=approved.tenancy_id,
            items=[
                SettlementItemInput(
                    title="Touch-up painting", category="cleaning", amount_paise=1000000
                )
            ],
        ),
        current_user=landlord,
        db=db_session,
    )
    settled = respond_to_settlement(
        settlement.id,
        SettlementRespondRequest(action="accept"),
        current_user=tenant,
        db=db_session,
    )
    assert settled.status == "settled"
    assert settled.refundable_amount_paise == 14000000

    # 10. Analytics & Admin Audit Logs
    analytics = get_analytics_overview(current_user=landlord, db=db_session)
    assert analytics.properties_count == 1
    assert analytics.total_rent_collected_paise == 4500000

    overview = admin_overview(_admin=admin, db=db_session)
    assert overview.tenancies_count == 1
    assert overview.audit_logs_count >= 10
    logs = list_audit_logs(limit=20, _admin=admin, db=db_session)
    assert len(logs) >= 10
