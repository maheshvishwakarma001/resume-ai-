import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.audit import AuditLog, Notification
from app.models.communication import (
    Conversation,
    ConversationParticipant,
    Enquiry,
    Message,
)
from app.models.identity import User
from app.models.property import Listing
from app.modules.auth.dependencies import get_current_user
from app.modules.enquiries.schemas import (
    EnquiryCreateRequest,
    EnquiryResponse,
    EnquiryUpdateRequest,
)

router = APIRouter(prefix="/api/v1/enquiries", tags=["Enquiries"])


@router.post("", response_model=EnquiryResponse, status_code=status.HTTP_201_CREATED)
def create_enquiry(
    payload: EnquiryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EnquiryResponse:
    listing = db.get(Listing, payload.listing_id)
    if listing is None or listing.status != "active":
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_available",
            message="Active listing not found",
        )
    if listing.created_by_id == current_user.id:
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="cannot_enquire_own_listing",
            message="You cannot submit an enquiry on your own listing",
        )

    enquiry = Enquiry(
        listing_id=listing.id,
        property_id=listing.property_id,
        tenant_id=current_user.id,
        recipient_id=listing.created_by_id,
        message=payload.message.strip(),
        status="open",
    )
    db.add(enquiry)
    db.flush()

    conversation = Conversation(
        listing_id=listing.id,
        subject=f"Enquiry: {listing.headline[:120]}",
    )
    db.add(conversation)
    db.flush()

    db.add(ConversationParticipant(conversation_id=conversation.id, user_id=current_user.id))
    db.add(
        ConversationParticipant(
            conversation_id=conversation.id, user_id=listing.created_by_id
        )
    )
    db.add(
        Message(
            conversation_id=conversation.id,
            sender_id=current_user.id,
            body=payload.message.strip(),
        )
    )
    db.add(
        Notification(
            user_id=listing.created_by_id,
            title="New property enquiry",
            body=f"New enquiry received for {listing.headline}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="enquiries.created",
            resource_type="enquiry",
            resource_id=str(enquiry.id),
            metadata_json={"listing_id": str(listing.id), "conversation_id": str(conversation.id)},
        )
    )
    db.commit()
    db.refresh(enquiry)

    return EnquiryResponse(
        id=enquiry.id,
        listing_id=enquiry.listing_id,
        property_id=enquiry.property_id,
        tenant_id=enquiry.tenant_id,
        recipient_id=enquiry.recipient_id,
        message=enquiry.message,
        status=enquiry.status,
        created_at=enquiry.created_at,
        conversation_id=conversation.id,
    )


@router.get("", response_model=list[EnquiryResponse])
def list_my_enquiries(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EnquiryResponse]:
    stmt = (
        select(Enquiry)
        .where(
            or_(
                Enquiry.tenant_id == current_user.id,
                Enquiry.recipient_id == current_user.id,
            )
        )
        .order_by(Enquiry.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    return [
        EnquiryResponse(
            id=r.id,
            listing_id=r.listing_id,
            property_id=r.property_id,
            tenant_id=r.tenant_id,
            recipient_id=r.recipient_id,
            message=r.message,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/{enquiry_id}", response_model=EnquiryResponse)
def update_enquiry_status(
    enquiry_id: uuid.UUID,
    payload: EnquiryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EnquiryResponse:
    enquiry = db.get(Enquiry, enquiry_id)
    if enquiry is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="enquiry_not_found",
            message="Enquiry not found",
        )
    if current_user.id not in {enquiry.tenant_id, enquiry.recipient_id}:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="enquiry_access_denied",
            message="You do not have access to this enquiry",
        )

    enquiry.status = payload.status
    db.commit()
    db.refresh(enquiry)
    return EnquiryResponse(
        id=enquiry.id,
        listing_id=enquiry.listing_id,
        property_id=enquiry.property_id,
        tenant_id=enquiry.tenant_id,
        recipient_id=enquiry.recipient_id,
        message=enquiry.message,
        status=enquiry.status,
        created_at=enquiry.created_at,
    )
