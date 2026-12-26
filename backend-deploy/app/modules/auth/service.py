from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid

from fastapi import status
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.audit import AuditLog
from app.models.identity import PasswordResetToken, User, UserProfile, UserSession
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserSummary


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def build_user_summary(user: User) -> UserSummary:
    profile = user.profile
    return UserSummary(
        id=user.id,
        email=user.email,
        phone=user.phone,
        role=UserRole(user.role),
        is_active=user.is_active,
        is_verified=user.is_verified,
        full_name=profile.full_name if profile else None,
        city=profile.city if profile else None,
        state=profile.state if profile else None,
    )


def _issue_session_tokens(
    db: Session,
    user: User,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    settings = get_settings()
    jti = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = UserSession(
        user_id=user.id,
        token_jti=jti,
        expires_at=expires_at,
        user_agent=user_agent[:255] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
    )
    db.add(session)
    db.flush()

    access_token = create_access_token(
        subject=str(user.id),
        extra_claims={"role": user.role},
    )
    refresh_token = create_refresh_token(subject=str(user.id), jti=jti)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=build_user_summary(user),
    )


def register_user(
    db: Session,
    payload: RegisterRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    """Register a new user, create their profile, record an audit log, and issue tokens."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise AppException(
            status_code=status.HTTP_409_CONFLICT,
            code="email_already_registered",
            message="An account with this email already exists",
        )

    if payload.phone:
        existing_phone = db.scalar(select(User).where(User.phone == payload.phone))
        if existing_phone is not None:
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                code="phone_already_registered",
                message="An account with this phone number already exists",
            )

    user = User(
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
        is_verified=False,
    )
    user.profile = UserProfile(
        full_name=payload.full_name.strip(),
        city=payload.city.strip() if payload.city else None,
        state=payload.state.strip() if payload.state else None,
    )
    db.add(user)
    db.flush()

    db.add(
        AuditLog(
            actor_id=user.id,
            action="auth.register",
            resource_type="user",
            resource_id=str(user.id),
            metadata_json={"role": user.role},
        )
    )

    tokens = _issue_session_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    db.commit()
    db.refresh(user)
    return tokens


def login_user(
    db: Session,
    payload: LoginRequest,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    """Authenticate user credentials and create a new refresh session."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
            message="Invalid email or password",
        )

    if not user.is_active:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="account_disabled",
            message="This account has been deactivated",
        )

    db.add(
        AuditLog(
            actor_id=user.id,
            action="auth.login",
            resource_type="user",
            resource_id=str(user.id),
        )
    )

    tokens = _issue_session_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    db.commit()
    return tokens


def refresh_user_session(
    db: Session,
    refresh_token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    """Validate refresh token, revoke old session (rotation), and issue new tokens."""
    try:
        claims = decode_token(refresh_token)
    except jwt.PyJWTError:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_refresh_token",
            message="Invalid or expired refresh token",
        )

    if claims.get("type") != "refresh" or not claims.get("jti") or not claims.get("sub"):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_refresh_token",
            message="Invalid refresh token",
        )

    session = db.scalar(select(UserSession).where(UserSession.token_jti == claims["jti"]))
    now = datetime.now(timezone.utc)
    if (
        session is None
        or session.revoked_at is not None
        or _ensure_utc(session.expires_at) <= now
    ):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="session_revoked_or_expired",
            message="Session is no longer valid",
        )

    user = db.get(User, uuid.UUID(str(claims["sub"])))
    if user is None or not user.is_active:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="user_inactive_or_missing",
            message="User account not found or inactive",
        )

    session.revoked_at = now
    tokens = _issue_session_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    db.commit()
    return tokens


def logout_user(db: Session, user: User, refresh_token: str | None) -> None:
    """Revoke the provided refresh session (or all active sessions for the user if omitted)."""
    now = datetime.now(timezone.utc)
    if refresh_token:
        try:
            claims = decode_token(refresh_token)
            jti = claims.get("jti")
            if jti:
                session = db.scalar(
                    select(UserSession).where(
                        UserSession.token_jti == jti,
                        UserSession.user_id == user.id,
                    )
                )
                if session and session.revoked_at is None:
                    session.revoked_at = now
        except jwt.PyJWTError:
            pass
    else:
        sessions = db.scalars(
            select(UserSession).where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
        ).all()
        for s in sessions:
            s.revoked_at = now

    db.add(
        AuditLog(
            actor_id=user.id,
            action="auth.logout",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()


def request_password_reset(db: Session, email: str) -> str | None:
    """Create a single-use password reset token if the user exists (never leaks account existence)."""
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return None

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
    )
    db.add(reset_record)
    db.add(
        AuditLog(
            actor_id=user.id,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()
    return raw_token


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> None:
    """Verify a password reset token, update password hash, and revoke active sessions."""
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    record = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    now = datetime.now(timezone.utc)
    if (
        record is None
        or record.used_at is not None
        or _ensure_utc(record.expires_at) <= now
    ):
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_reset_token",
            message="Password reset token is invalid or expired",
        )

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="user_not_found",
            message="User account not found",
        )

    user.password_hash = hash_password(new_password)
    record.used_at = now

    active_sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for s in active_sessions:
        s.revoked_at = now

    db.add(
        AuditLog(
            actor_id=user.id,
            action="auth.password_reset_confirmed",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()
