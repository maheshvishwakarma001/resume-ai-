import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog
from app.models.identity import UserSession
from app.modules.auth.dependencies import get_current_user, require_permission, require_roles
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.auth.service import (
    confirm_password_reset,
    login_user,
    logout_user,
    refresh_user_session,
    register_user,
    request_password_reset,
)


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


def test_register_and_duplicate_email_rejected(db_session: Session) -> None:
    tokens = register_user(
        db_session,
        RegisterRequest(
            email="Aarav@RentSafe.in",
            password="StrongPassword#123",
            full_name="Aarav Mehta",
            role="tenant",
            city="Bengaluru",
            state="Karnataka",
        ),
    )
    assert tokens.access_token
    assert tokens.refresh_token
    assert tokens.user.email == "aarav@rentsafe.in"
    assert tokens.user.role == UserRole.TENANT
    assert tokens.user.full_name == "Aarav Mehta"

    audit = db_session.scalar(select(AuditLog).where(AuditLog.action == "auth.register"))
    assert audit is not None

    with pytest.raises(AppException) as exc:
        register_user(
            db_session,
            RegisterRequest(
                email="aarav@rentsafe.in",
                password="AnotherPassword#123",
                full_name="Duplicate",
            ),
        )
    assert exc.value.status_code == 409


def test_login_refresh_rotation_and_logout_revocation(db_session: Session) -> None:
    register_user(
        db_session,
        RegisterRequest(
            email="landlord@rentsafe.in",
            password="LandlordPassword#123",
            full_name="Priya Sharma",
            role="landlord",
        ),
    )

    with pytest.raises(AppException) as bad_login:
        login_user(
            db_session,
            LoginRequest(email="landlord@rentsafe.in", password="wrong-password"),
        )
    assert bad_login.value.status_code == 401

    login_tokens = login_user(
        db_session,
        LoginRequest(email="landlord@rentsafe.in", password="LandlordPassword#123"),
    )

    rotated = refresh_user_session(db_session, login_tokens.refresh_token)
    assert rotated.refresh_token != login_tokens.refresh_token

    # Reusing rotated refresh token must fail
    with pytest.raises(AppException) as reused:
        refresh_user_session(db_session, login_tokens.refresh_token)
    assert reused.value.status_code == 401

    # Current user dependency resolves from Bearer access token
    current_user = get_current_user(
        credentials=HTTPAuthorizationCredentials(
            scheme="Bearer", credentials=rotated.access_token
        ),
        db=db_session,
    )
    assert current_user.email == "landlord@rentsafe.in"

    # Logout revokes the active refresh session
    logout_user(db_session, current_user, rotated.refresh_token)
    with pytest.raises(AppException) as revoked:
        refresh_user_session(db_session, rotated.refresh_token)
    assert revoked.value.status_code == 401


def test_password_reset_revokes_sessions(db_session: Session) -> None:
    tokens = register_user(
        db_session,
        RegisterRequest(
            email="broker@rentsafe.in",
            password="InitialPassword#123",
            full_name="Rohan Verma",
            role="broker",
        ),
    )

    raw_token = request_password_reset(db_session, "broker@rentsafe.in")
    assert raw_token is not None

    confirm_password_reset(db_session, raw_token, "UpdatedPassword#456")

    # Old refresh session must be revoked
    active_sessions = db_session.scalars(
        select(UserSession).where(UserSession.revoked_at.is_(None))
    ).all()
    assert len(active_sessions) == 0

    # New password works
    new_login = login_user(
        db_session,
        LoginRequest(email="broker@rentsafe.in", password="UpdatedPassword#456"),
    )
    assert new_login.access_token
    assert new_login.refresh_token != tokens.refresh_token


def test_rbac_role_and_permission_dependencies(db_session: Session) -> None:
    tenant_tokens = register_user(
        db_session,
        RegisterRequest(
            email="tenant@rentsafe.in",
            password="TenantPassword#123",
            full_name="Tenant User",
            role="tenant",
        ),
    )
    tenant = get_current_user(
        credentials=HTTPAuthorizationCredentials(
            scheme="Bearer", credentials=tenant_tokens.access_token
        ),
        db=db_session,
    )

    landlord_only = require_roles(UserRole.LANDLORD)
    with pytest.raises(AppException) as forbidden:
        landlord_only(tenant)
    assert forbidden.value.status_code == 403

    perm_check = require_permission("listings:read")
    assert perm_check(tenant).id == tenant.id
