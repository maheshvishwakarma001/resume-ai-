from datetime import date, timedelta
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.models.identity import User
from app.models.tenancy import Deposit, Tenancy
from app.modules.agreements.schemas import AgreementNewVersionRequest, ClauseInput
from app.modules.agreements.service import (
    add_agreement_version,
    approve_current_agreement_version,
    get_agreement_detail,
)
from app.modules.applications.schemas import ApplicationCreateRequest, ApplicationReviewRequest
from app.modules.applications.service import (
    review_application,
    submit_application,
    withdraw_application,
)
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user
from app.modules.listings.schemas import ListingCreateRequest
from app.modules.listings.service import create_listing
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property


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


def _create_user(db: Session, email: str, role: str) -> User:
    tokens = register_user(
        db,
        RegisterRequest(
            email=email,
            password="StrongPassword#123",
            full_name=email.split("@")[0].title(),
            role=role,  # type: ignore[arg-type]
        ),
    )
    user = db.get(User, tokens.user.id)
    assert user is not None
    return user


def test_application_approval_versioning_and_dual_execution(db_session: Session) -> None:
    landlord = _create_user(db_session, "owner@rentsafe.in", "landlord")
    tenant = _create_user(db_session, "tenant@rentsafe.in", "tenant")

    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="Lower Parel 2BHK",
            property_type="apartment",
            bhk=2,
            area_sqft=1100,
            furnishing="fully_furnished",
            address=PropertyAddressInput(
                line1="Senapati Bapat Marg",
                locality="Lower Parel",
                city="Mumbai",
                state="Maharashtra",
                pincode="400013",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="Furnished 2BHK in Lower Parel",
            monthly_rent_paise=7500000,
            security_deposit_paise=25000000,
            status="active",
        ),
    )

    app_resp = submit_application(
        db_session,
        tenant,
        ApplicationCreateRequest(
            listing_id=listing.id,
            move_in_date=date.today() + timedelta(days=10),
            lease_months=11,
            occupants_count=2,
            employment_status="Salaried",
            monthly_income_paise=22000000,
        ),
    )
    assert app_resp.status == "submitted"

    # Tenant cannot approve their own application
    with pytest.raises(AppException) as forbidden:
        review_application(
            db_session,
            app_resp.id,
            tenant,
            ApplicationReviewRequest(decision="approved"),
        )
    assert forbidden.value.status_code == 403

    # Landlord approves -> Tenancy + Agreement v1 created with Maharashtra note
    approved = review_application(
        db_session,
        app_resp.id,
        landlord,
        ApplicationReviewRequest(decision="approved", notes="Income verified"),
    )
    assert approved.status == "approved"
    assert approved.tenancy_id is not None
    assert approved.agreement_id is not None

    agreement = get_agreement_detail(db_session, approved.agreement_id, tenant)
    assert agreement.current_version == 1
    assert "Maharashtra" in agreement.compliance_note
    assert len(agreement.versions[0].clauses) == 4

    # Landlord publishes v2 with updated pet clause
    v2 = add_agreement_version(
        db_session,
        agreement.id,
        landlord,
        AgreementNewVersionRequest(
            summary="Added society pet policy clause",
            clauses=[
                ClauseInput(
                    title="Rent & Deposit",
                    body="Rent INR 75,000/month and deposit INR 2,50,000.",
                ),
                ClauseInput(
                    title="Society Rules",
                    body="Tenant agrees to abide by society bylaws and pet guidelines.",
                ),
            ],
        ),
    )
    assert v2.current_version == 2

    # Tenant approves v2 -> still pending landlord approval
    after_tenant = approve_current_agreement_version(db_session, agreement.id, tenant)
    assert after_tenant.status == "pending_approval"

    # Landlord approves v2 -> executed, tenancy active, deposit ledger created
    executed = approve_current_agreement_version(db_session, agreement.id, landlord)
    assert executed.status == "executed"

    tenancy = db_session.get(Tenancy, approved.tenancy_id)
    assert tenancy is not None
    assert tenancy.status == "active"

    deposit = db_session.scalar(select(Deposit).where(Deposit.tenancy_id == tenancy.id))
    assert deposit is not None
    assert deposit.held_amount_paise == 25000000
    assert deposit.status == "held"


def test_tenant_can_withdraw_pending_application(db_session: Session) -> None:
    landlord = _create_user(db_session, "host3@rentsafe.in", "landlord")
    tenant = _create_user(db_session, "renter3@rentsafe.in", "tenant")

    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="Adyar 2BHK",
            property_type="apartment",
            bhk=2,
            area_sqft=1050,
            furnishing="unfurnished",
            address=PropertyAddressInput(
                line1="Gandhi Nagar",
                locality="Adyar",
                city="Chennai",
                state="Tamil Nadu",
                pincode="600020",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="2BHK in Adyar",
            monthly_rent_paise=2800000,
            security_deposit_paise=10000000,
            status="active",
        ),
    )

    app_resp = submit_application(
        db_session,
        tenant,
        ApplicationCreateRequest(
            listing_id=listing.id,
            move_in_date=date.today() + timedelta(days=5),
            lease_months=11,
            occupants_count=1,
            employment_status="Self-employed",
            monthly_income_paise=15000000,
        ),
    )
    withdrawn = withdraw_application(db_session, app_resp.id, tenant)
    assert withdrawn.status == "withdrawn"
