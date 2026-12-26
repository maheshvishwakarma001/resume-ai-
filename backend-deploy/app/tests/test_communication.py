from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.models.identity import User
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user
from app.modules.enquiries.router import create_enquiry
from app.modules.enquiries.schemas import EnquiryCreateRequest
from app.modules.listings.schemas import ListingCreateRequest
from app.modules.listings.service import create_listing
from app.modules.messaging.router import list_conversations, list_messages, send_message
from app.modules.messaging.schemas import MessageCreateRequest
from app.modules.notifications.router import list_notifications, mark_notification_read
from app.modules.properties.schemas import PropertyAddressInput, PropertyCreateRequest
from app.modules.properties.service import create_property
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


def test_enquiry_creates_conversation_and_enforces_participants(db_session: Session) -> None:
    landlord = _create_user(db_session, "owner@rentsafe.in", "landlord")
    tenant = _create_user(db_session, "tenant@rentsafe.in", "tenant")
    outsider = _create_user(db_session, "outsider@rentsafe.in", "tenant")

    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="HSR Layout 2BHK",
            property_type="apartment",
            bhk=2,
            area_sqft=1200,
            furnishing="semi_furnished",
            address=PropertyAddressInput(
                line1="27th Main",
                locality="HSR Layout",
                city="Bengaluru",
                state="Karnataka",
                pincode="560102",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="Quiet 2BHK in HSR Layout",
            monthly_rent_paise=3800000,
            security_deposit_paise=12000000,
            status="active",
        ),
    )

    enquiry = create_enquiry(
        EnquiryCreateRequest(
            listing_id=listing.id,
            message="Hi, is this apartment available from the 1st of next month?",
        ),
        current_user=tenant,
        db=db_session,
    )
    assert enquiry.conversation_id is not None

    # Landlord sees conversation and notification
    convs = list_conversations(current_user=landlord, db=db_session)
    assert len(convs) == 1
    notifs = list_notifications(current_user=landlord, db=db_session)
    assert len(notifs) == 1
    assert notifs[0].is_read is False

    # Landlord replies
    reply = send_message(
        enquiry.conversation_id,
        MessageCreateRequest(body="Yes, it is available from the 1st."),
        current_user=landlord,
        db=db_session,
    )
    assert reply.sender_id == landlord.id

    msgs = list_messages(enquiry.conversation_id, current_user=tenant, db=db_session)
    assert len(msgs) == 2

    # Outsider cannot read or post in conversation
    with pytest.raises(AppException) as err:
        list_messages(enquiry.conversation_id, current_user=outsider, db=db_session)
    assert err.value.status_code == 403


def test_visit_scheduling_host_confirmation_and_notifications(db_session: Session) -> None:
    landlord = _create_user(db_session, "host2@rentsafe.in", "landlord")
    tenant = _create_user(db_session, "tenant2@rentsafe.in", "tenant")

    prop = create_property(
        db_session,
        landlord,
        PropertyCreateRequest(
            title="Powai 1BHK",
            property_type="apartment",
            bhk=1,
            area_sqft=650,
            furnishing="fully_furnished",
            address=PropertyAddressInput(
                line1="Hiranandani Gardens",
                locality="Powai",
                city="Mumbai",
                state="Maharashtra",
                pincode="400076",
            ),
        ),
    )
    listing = create_listing(
        db_session,
        landlord,
        ListingCreateRequest(
            property_id=prop.id,
            headline="Furnished 1BHK in Powai",
            monthly_rent_paise=4500000,
            security_deposit_paise=15000000,
            status="active",
        ),
    )

    visit = request_visit(
        VisitCreateRequest(
            listing_id=listing.id,
            scheduled_at=datetime.now(timezone.utc) + timedelta(days=2),
            visit_type="in_person",
            notes="Evening slot preferred",
        ),
        current_user=tenant,
        db=db_session,
    )
    assert visit.status == "requested"

    # Tenant cannot confirm their own visit
    with pytest.raises(AppException) as forbidden:
        update_visit(
            visit.id,
            VisitUpdateRequest(status="confirmed"),
            current_user=tenant,
            db=db_session,
        )
    assert forbidden.value.status_code == 403

    # Host confirms visit -> tenant receives notification
    confirmed = update_visit(
        visit.id,
        VisitUpdateRequest(status="confirmed"),
        current_user=landlord,
        db=db_session,
    )
    assert confirmed.status == "confirmed"

    tenant_notifs = list_notifications(current_user=tenant, db=db_session)
    assert len(tenant_notifs) == 1
    read_notif = mark_notification_read(
        tenant_notifs[0].id, current_user=tenant, db=db_session
    )
    assert read_notif.is_read is True
