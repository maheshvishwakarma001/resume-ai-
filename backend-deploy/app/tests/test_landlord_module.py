import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.identity import User
from app.modules.auth.dependencies import require_roles
from app.modules.landlord.router import (
    create_document,
    delete_document,
    get_landlord_dashboard,
    get_landlord_profile,
    list_landlord_tenants,
    submit_identity_verification,
    submit_property_ownership,
    update_landlord_profile,
    upsert_landlord_business,
)
from app.modules.landlord.schemas import (
    DocumentCreateRequest,
    IdentityVerificationRequest,
    LandlordBusinessRequest,
    LandlordProfileUpdateRequest,
    OwnershipSubmissionRequest,
)
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property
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


def test_landlord_profile_kyc_masking_ownership_and_documents(db_session: Session) -> None:
    landlord, tenant, _tenancy_id = _setup_active_tenancy(db_session)

    # Tenant blocked from landlord-only endpoints
    guard = require_roles(UserRole.LANDLORD)
    with pytest.raises(AppException) as forbidden:
        guard(tenant)
    assert forbidden.value.status_code == 403

    # Update profile + optional business
    profile = update_landlord_profile(
        LandlordProfileUpdateRequest(
            full_name="Priya Sharma",
            phone="+91-9876543210",
            occupation="Property Investor",
            communication_address="Indiranagar, Bengaluru",
        ),
        current_user=landlord,
        db=db_session,
    )
    assert profile.completion_percentage >= 60

    biz = upsert_landlord_business(
        LandlordBusinessRequest(
            business_name="Sharma Estates LLP",
            business_type="property_management_company",
            gstin="29ABCDE1234F1Z5",
        ),
        current_user=landlord,
        db=db_session,
    )
    assert biz.business_name == "Sharma Estates LLP"

    # KYC number must be masked
    kyc = submit_identity_verification(
        IdentityVerificationRequest(
            document_type="aadhaar",
            document_number="1234 5678 9012",
        ),
        current_user=landlord,
        db=db_session,
    )
    assert kyc.masked_number == "XXXXXXXX9012"
    assert "1234" not in kyc.masked_number

    # Property ownership verification (separate from KYC)
    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="HSR Villa",
            property_type="villa",
            bhk=3,
            area_sqft=2100,
            furnishing="semi_furnished",
            address=PropertyAddressInput(
                line1="Sector 2",
                locality="HSR Layout",
                city="Bengaluru",
                state="Karnataka",
                pincode="560102",
            ),
        ),
    )
    ownership = submit_property_ownership(
        prop.id,
        OwnershipSubmissionRequest(
            ownership_type="sole_ownership",
            document_type="sale_deed",
            reference_number="DEED-KA-2026-881",
        ),
        current_user=landlord,
        db=db_session,
    )
    assert ownership.status == "pending"

    final_profile = get_landlord_profile(current_user=landlord, db=db_session)
    assert final_profile.completion_percentage == 100

    # Tenant directory & dashboard metrics
    tenants = list_landlord_tenants(current_user=landlord, db=db_session)
    assert len(tenants) == 1
    assert tenants[0].tenant_email == "tenant6@rentsafe.in"

    dash = get_landlord_dashboard(current_user=landlord, db=db_session)
    assert dash.total_properties == 2
    assert dash.occupied_properties == 1
    assert dash.vacant_properties == 1
    assert dash.active_tenants == 1

    # Documents & ownership check
    doc = create_document(
        DocumentCreateRequest(
            property_id=prop.id,
            category="property",
            title="Property Tax Receipt 2026",
            file_name="tax_2026.pdf",
        ),
        current_user=landlord,
        db=db_session,
    )
    delete_document(doc.id, current_user=landlord, db=db_session)
