import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.models.identity import User
from app.modules.auth.dependencies import require_roles
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user
from app.modules.listings.schemas import (
    ListingCreateRequest,
    ListingModerationRequest,
    ListingUpdateRequest,
)
from app.modules.listings.service import (
    create_listing,
    moderate_listing,
    search_active_listings,
    update_listing,
)
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property, update_property
from app.modules.properties.schemas import PropertyUpdateRequest
from app.modules.saved_listings.router import list_saved_listings, save_listing, unsave_listing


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


def _make_user(db: Session, email: str, role: str) -> User:
    if role == UserRole.ADMIN.value:
        admin = User(
            email=email,
            password_hash=hash_password("AdminPass#123"),
            role=UserRole.ADMIN.value,
            is_active=True,
            is_verified=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        return admin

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


def test_property_listing_search_and_ownership(db_session: Session) -> None:
    landlord1 = _make_user(db_session, "owner1@rentsafe.in", "landlord")
    landlord2 = _make_user(db_session, "owner2@rentsafe.in", "landlord")

    prop1 = create_property(
        db_session,
        landlord1,
        PropertyCreateRequest(
            title="Indiranagar 2BHK Residence",
            property_type="apartment",
            bhk=2,
            area_sqft=1180,
            furnishing="semi_furnished",
            address=PropertyAddressInput(
                line1="12th Main, HAL 2nd Stage",
                locality="Indiranagar",
                city="Bengaluru",
                state="Karnataka",
                pincode="560038",
            ),
        ),
    )
    prop2 = create_property(
        db_session,
        landlord2,
        PropertyCreateRequest(
            title="Bandra West Studio",
            property_type="studio",
            bhk=1,
            area_sqft=540,
            furnishing="fully_furnished",
            address=PropertyAddressInput(
                line1="Pali Hill Road",
                locality="Bandra West",
                city="Mumbai",
                state="Maharashtra",
                pincode="400050",
            ),
        ),
    )

    listing1 = create_listing(
        db_session,
        landlord1,
        ListingCreateRequest(
            property_id=prop1.id,
            headline="Bright 2BHK near Indiranagar Metro",
            description="Corner unit with covered parking.",
            monthly_rent_paise=4200000,  # ₹42,000
            security_deposit_paise=15000000,  # ₹1,50,000
            status="active",
        ),
    )
    create_listing(
        db_session,
        landlord2,
        ListingCreateRequest(
            property_id=prop2.id,
            headline="Furnished Studio in Bandra",
            monthly_rent_paise=6500000,  # ₹65,000
            security_deposit_paise=20000000,
            status="active",
        ),
    )

    # Filter by city & max rent
    bengaluru_results = search_active_listings(
        db_session, city="bengaluru", max_rent_paise=5000000
    )
    assert bengaluru_results.total == 1
    assert bengaluru_results.items[0].id == listing1.id
    assert bengaluru_results.items[0].currency == "INR"

    # Non-owner cannot edit another landlord's property or listing
    with pytest.raises(AppException) as prop_err:
        update_property(
            db_session, prop1.id, landlord2, PropertyUpdateRequest(title="Hijacked")
        )
    assert prop_err.value.status_code == 403

    with pytest.raises(AppException) as list_err:
        update_listing(
            db_session, listing1.id, landlord2, ListingUpdateRequest(status="paused")
        )
    assert list_err.value.status_code == 403


def test_saved_listings_and_admin_moderation(db_session: Session) -> None:
    landlord = _make_user(db_session, "host@rentsafe.in", "landlord")
    tenant = _make_user(db_session, "renter@rentsafe.in", "tenant")
    admin = _make_user(db_session, "admin@rentsafe.in", "admin")

    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="Koramangala 3BHK",
            property_type="apartment",
            bhk=3,
            area_sqft=1650,
            furnishing="fully_furnished",
            address=PropertyAddressInput(
                line1="4th Block",
                locality="Koramangala",
                city="Bengaluru",
                state="Karnataka",
                pincode="560034",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="Spacious 3BHK in Koramangala",
            monthly_rent_paise=5800000,
            security_deposit_paise=20000000,
            status="active",
        ),
    )

    save_listing(listing.id, current_user=tenant, db=db_session)
    saved = list_saved_listings(current_user=tenant, db=db_session)
    assert len(saved) == 1
    assert saved[0].id == listing.id

    unsave_listing(listing.id, current_user=tenant, db=db_session)
    assert list_saved_listings(current_user=tenant, db=db_session) == []

    # Non-admin blocked from admin moderation dependency
    admin_guard = require_roles(UserRole.ADMIN)
    with pytest.raises(AppException) as forbidden:
        admin_guard(tenant)
    assert forbidden.value.status_code == 403

    # Admin flags listing -> removed from active public search
    moderated = moderate_listing(
        db_session,
        listing.id,
        admin,
        ListingModerationRequest(status="flagged", reason="Duplicate photos"),
    )
    assert moderated.status == "flagged"
    active_after = search_active_listings(db_session)
    assert active_after.total == 0
