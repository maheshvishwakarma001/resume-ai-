import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import Notification
from app.models.identity import User
from app.modules.auth.dependencies import get_current_user
from app.modules.notifications.schemas import NotificationResponse

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    return [
        NotificationResponse(
            id=n.id,
            title=n.title,
            body=n.body,
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    notif = db.get(Notification, notification_id)
    if notif is None or notif.user_id != current_user.id:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="notification_not_found",
            message="Notification not found",
        )
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationResponse(
        id=notif.id,
        title=notif.title,
        body=notif.body,
        is_read=notif.is_read,
        created_at=notif.created_at,
    )
