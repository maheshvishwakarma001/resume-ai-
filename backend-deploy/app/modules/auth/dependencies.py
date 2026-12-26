from collections.abc import Callable
import uuid
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole, has_permission
from app.core.security import decode_token
from app.models.identity import User

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate Bearer JWT access token and return the active User."""
    if credentials is None or not credentials.credentials:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="not_authenticated",
            message="Authentication credentials were not provided",
        )

    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token",
            message="Invalid or expired access token",
        )

    if payload.get("type") != "access" or not payload.get("sub"):
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token_type",
            message="Invalid access token",
        )

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_token_subject",
            message="Invalid token subject",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="user_inactive_or_missing",
            message="User account not found or inactive",
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency enforcing that the current user holds one of the allowed roles."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = UserRole(current_user.role)
        if user_role not in allowed_roles and user_role != UserRole.ADMIN:
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="insufficient_role",
                message="You do not have permission to perform this action",
            )
        return current_user

    return _checker


def require_permission(permission: str) -> Callable[[User], User]:
    """Dependency enforcing a named RBAC permission."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = UserRole(current_user.role)
        if not has_permission(user_role, permission):
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="forbidden",
                message=f"Missing required permission: {permission}",
            )
        return current_user

    return _checker
