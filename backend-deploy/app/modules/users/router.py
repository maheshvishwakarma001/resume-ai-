from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import AuditLog
from app.models.identity import User, UserProfile
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import UserSummary
from app.modules.auth.service import build_user_summary
from app.modules.users.schemas import UpdateProfileRequest

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get("/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    """Return the authenticated user's profile and role summary."""
    return build_user_summary(current_user)


@router.patch("/me", response_model=UserSummary)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    """Update the authenticated user's profile fields."""
    if payload.phone is not None:
        cleaned_phone = payload.phone.strip() or None
        if cleaned_phone and cleaned_phone != current_user.phone:
            existing = db.scalar(select(User).where(User.phone == cleaned_phone))
            if existing is not None:
                raise AppException(
                    status_code=status.HTTP_409_CONFLICT,
                    code="phone_already_in_use",
                    message="Phone number is already registered to another account",
                )
        current_user.phone = cleaned_phone

    if current_user.profile is None:
        current_user.profile = UserProfile(full_name=payload.full_name or "RentSafe User")

    if payload.full_name is not None:
        current_user.profile.full_name = payload.full_name.strip()
    if payload.city is not None:
        current_user.profile.city = payload.city.strip() or None
    if payload.state is not None:
        current_user.profile.state = payload.state.strip() or None

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="users.profile_updated",
            resource_type="user",
            resource_id=str(current_user.id),
        )
    )
    db.commit()
    db.refresh(current_user)
    return build_user_summary(current_user)
