from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.identity import User
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    PasswordResetConfirmBody,
    PasswordResetRequestBody,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.auth.service import (
    confirm_password_reset,
    login_user,
    logout_user,
    refresh_user_session,
    register_user,
    request_password_reset,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return register_user(
        db=db,
        payload=payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return login_user(
        db=db,
        payload=payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return refresh_user_session(
        db=db,
        refresh_token=payload.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    logout_user(
        db=db,
        user=current_user,
        refresh_token=payload.refresh_token if payload else None,
    )


@router.post("/password-reset/request")
def password_reset_request(
    payload: PasswordResetRequestBody,
    db: Session = Depends(get_db),
) -> dict:
    # Token is intentionally not returned in HTTP response to avoid leaking account existence.
    request_password_reset(db=db, email=payload.email)
    return {"message": "If an account exists for this email, a reset link has been queued."}


@router.post("/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmBody,
    db: Session = Depends(get_db),
) -> dict:
    confirm_password_reset(db=db, raw_token=payload.token, new_password=payload.new_password)
    return {"message": "Password has been updated."}
