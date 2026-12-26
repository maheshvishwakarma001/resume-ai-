import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import Notification
from app.models.communication import Conversation, ConversationParticipant, Message
from app.models.identity import User
from app.modules.auth.dependencies import get_current_user
from app.modules.messaging.schemas import (
    ConversationResponse,
    MessageCreateRequest,
    MessageResponse,
)

router = APIRouter(prefix="/api/v1/conversations", tags=["Messaging"])


def _require_participant(
    db: Session, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="conversation_not_found",
            message="Conversation not found",
        )
    participant = db.scalar(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        )
    )
    if participant is None:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="conversation_access_denied",
            message="You are not a participant in this conversation",
        )
    return conv


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    stmt = (
        select(Conversation)
        .join(
            ConversationParticipant,
            ConversationParticipant.conversation_id == Conversation.id,
        )
        .where(ConversationParticipant.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    return [
        ConversationResponse(
            id=c.id,
            listing_id=c.listing_id,
            subject=c.subject,
            created_at=c.created_at,
        )
        for c in rows
    ]


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def list_messages(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageResponse]:
    _require_participant(db, conversation_id, current_user.id)
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    ).all()
    return [
        MessageResponse(
            id=m.id,
            conversation_id=m.conversation_id,
            sender_id=m.sender_id,
            body=m.body,
            created_at=m.created_at,
        )
        for m in rows
    ]


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    conv = _require_participant(db, conversation_id, current_user.id)
    msg = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        body=payload.body.strip(),
    )
    db.add(msg)

    other_participants = db.scalars(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id != current_user.id,
        )
    ).all()
    for p in other_participants:
        db.add(
            Notification(
                user_id=p.user_id,
                title="New message",
                body=f"New message in {conv.subject}.",
            )
        )

    db.commit()
    db.refresh(msg)
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        sender_id=msg.sender_id,
        body=msg.body,
        created_at=msg.created_at,
    )
