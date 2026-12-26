from datetime import date, timedelta
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.models.identity import User
from app.modules.agreements.service import approve_current_agreement_version
from app.modules.applications.schemas import ApplicationCreateRequest, ApplicationReviewRequest
from app.modules.applications.service import review_application, submit_application
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user
from app.modules.deposits.router import list_deposits
from app.modules.inspections.router import acknowledge_inspection, create_inspection
from app.modules.inspections.schemas import InspectionCreateRequest, InspectionItemInput
from app.modules.listings.schemas import ListingCreateRequest
from app.modules.listings.service import create_listing
from app.modules.payments.router import (
    generate_rent_schedules,
    list_payments,
    record_payment,
)
from app.modules.payments.schemas import GenerateScheduleRequest, PaymentCreateRequest
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property
from app.modules.settlements.router import propose_settlement, respond_to_settlement
from app.modules.settlements.schemas import (
    SettlementCreateRequest,
    SettlementItemInput,
    SettlementRespondRequest,
)
from app.modules.tenancies.router import get_tenancy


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


def _setup_active_tenancy(db: Session):
    landlord_t = register_user(
        db,
        RegisterRequest(
            email="landlord6@rentsafe.in",
            password="StrongPassword#123",
            full_name="Landlord Six",
            role="landlord",
        ),
    )
    tenant_t = register_user(
        db,
        RegisterRequest(
            email="tenant6@rentsafe.in",
            password="StrongPassword#123",
            full_name="Tenant Six",
            role="tenant",
        ),
    )
    landlord = db.get(User, landlord_t.user.id)
    tenant = db.get(User, tenant_t.user.id)
    assert landlord and tenant

    prop = create_property(
        db,
        landlord,
        PropertyCreateRequest(
            title="Whitefield 2BHK",
            property_type="apartment",
            bhk=2,
            area_sqft=1200,
            furnishing="semi_furnished",
            address=PropertyAddressInput(
                line1="ITPL Main Road",
                locality="Whitefield",
                city="Bengaluru",
                state="Karnataka",
                pincode="560066",
            ),
        ),
    )
    listing = create_listing(
        db,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="2BHK near ITPL",
            monthly_rent_paise=3500000,
            security_deposit_paise=12000000,
            status="active",
        ),
    )
    app_resp = submit_application(
        db,
        tenant,
        ApplicationCreateRequest(
            listing_id=listing.id,
            move_in_date=date.today(),
            lease_months=11,
            occupants_count=2,
            employment_status="Salaried",
            monthly_income_paise=15000000,
        ),
    )
    approved = review_application(
        db,
        app_resp.id,
        landlord,
        ApplicationReviewRequest(decision="approved"),
    )
    assert approved.agreement_id and approved.tenancy_id
    approve_current_agreement_version(db, approved.agreement_id, landlord)
    approve_current_agreement_version(db, approved.agreement_id, tenant)
    return landlord, tenant, approved.tenancy_id


def test_inspections_idempotent_payments_and_settlement(db_session: Session) -> None:
    landlord, tenant, tenancy_id = _setup_active_tenancy(db_session)

    # 1. Move-in inspection + tenant acknowledgement
    insp = create_inspection(
        InspectionCreateRequest(
            tenancy_id=tenancy_id,
            inspection_type="move_in",
            summary="Clean handover",
            items=[
                InspectionItemInput(
                    room_name="Living Room",
                    item_name="Walls & Paint",
                    condition="good",
                )
            ],
        ),
        current_user=landlord,
        db=db_session,
    )
    assert insp.status == "submitted"
    acked = acknowledge_inspection(insp.id, current_user=tenant, db=db_session)
    assert acked.status == "acknowledged"
    assert tenant.id in acked.acknowledged_by_ids

    # 2. Rent schedule generation + idempotent payment
    schedules = generate_rent_schedules(
        GenerateScheduleRequest(tenancy_id=tenancy_id, months=3),
        current_user=landlord,
        db=db_session,
    )
    assert len(schedules) == 3

    pay1 = record_payment(
        PaymentCreateRequest(
            tenancy_id=tenancy_id,
            schedule_id=schedules[0].id,
            amount_paise=3500000,
            idempotency_key="rent-m1-unique-key",
        ),
        current_user=tenant,
        db=db_session,
    )
    # Re-posting same idempotency_key returns existing payment without duplicating
    pay1_dup = record_payment(
        PaymentCreateRequest(
            tenancy_id=tenancy_id,
            schedule_id=schedules[0].id,
            amount_paise=3500000,
            idempotency_key="rent-m1-unique-key",
        ),
        current_user=tenant,
        db=db_session,
    )
    assert pay1_dup.id == pay1.id
    assert len(list_payments(current_user=tenant, db=db_session)) == 1

    # 3. Settlement rejects deductions exceeding deposit
    with pytest.raises(AppException) as exceed_err:
        propose_settlement(
            SettlementCreateRequest(
                tenancy_id=tenancy_id,
                items=[
                    SettlementItemInput(
                        title="Excessive claim",
                        category="damage",
                        amount_paise=15000000,
                    )
                ],
            ),
            current_user=landlord,
            db=db_session,
        )
    assert exceed_err.value.status_code == 400

    # Valid settlement -> tenant accepts -> deposit & tenancy settled
    settlement = propose_settlement(
        SettlementCreateRequest(
            tenancy_id=tenancy_id,
            items=[
                SettlementItemInput(
                    title="Deep cleaning",
                    category="cleaning",
                    amount_paise=500000,
                )
            ],
        ),
        current_user=landlord,
        db=db_session,
    )
    assert settlement.gross_deposit_paise == 12000000
    assert settlement.total_deductions_paise == 500000
    assert settlement.refundable_amount_paise == 11500000

    settled = respond_to_settlement(
        settlement.id,
        SettlementRespondRequest(action="accept"),
        current_user=tenant,
        db=db_session,
    )
    assert settled.status == "settled"

    deposits = list_deposits(current_user=tenant, db=db_session)
    assert deposits[0].status == "settled"
    assert len(deposits[0].transactions) == 2

    tenancy = get_tenancy(tenancy_id, current_user=tenant, db=db_session)
    assert tenancy.status == "completed"
