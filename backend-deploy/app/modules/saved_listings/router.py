import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.exceptions import AppException
from app.models.identity import User
from app.models.property import Listing, Property, SavedListing
from app.modules.auth.dependencies import get_current_user
from app.modules.listings.schemas import ListingResponse
from app.modules.listings.service import to_listing_response

router = APIRouter(prefix="/api/v1/saved-listings", tags=["Saved Listings"])


@router.get("", response_model=list[ListingResponse])
def list_saved_listings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ListingResponse]:
    stmt = (
        select(Listing)
        .join(SavedListing, SavedListing.listing_id == Listing.id)
        .options(joinedload(Listing.property).joinedload(Property.address))
        .where(SavedListing.user_id == current_user.id)
        .order_by(SavedListing.created_at.desc())
    )
    listings = db.scalars(stmt).all()
    return [to_listing_response(item) for item in listings]


@router.post("/{listing_id}", status_code=status.HTTP_201_CREATED)
def save_listing(
    listing_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_found",
            message="Listing not found",
        )

    existing = db.scalar(
        select(SavedListing).where(
            SavedListing.user_id == current_user.id,
            SavedListing.listing_id == listing_id,
        )
    )
    if existing is None:
        db.add(SavedListing(user_id=current_user.id, listing_id=listing_id))
        db.commit()
    return {"saved": True, "listing_id": str(listing_id)}


@router.delete("/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
def unsave_listing(
    listing_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    existing = db.scalar(
        select(SavedListing).where(
            SavedListing.user_id == current_user.id,
            SavedListing.listing_id == listing_id,
        )
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
