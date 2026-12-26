import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import UserRole
from app.models.identity import User
from app.modules.auth.dependencies import require_roles
from app.modules.listings.schemas import (
    ListingCreateRequest,
    ListingListResponse,
    ListingModerationRequest,
    ListingResponse,
    ListingUpdateRequest,
)
from app.modules.listings.service import (
    create_listing,
    get_listing_detail,
    list_my_listings,
    moderate_listing,
    search_active_listings,
    update_listing,
)

router = APIRouter(prefix="/api/v1/listings", tags=["Listings"])


@router.post("", response_model=ListingResponse, status_code=status.HTTP_201_CREATED)
def create_listing_endpoint(
    payload: ListingCreateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> ListingResponse:
    return create_listing(db=db, actor=current_user, payload=payload)


@router.get("", response_model=ListingListResponse)
def search_listings_endpoint(
    city: str | None = None,
    locality: str | None = None,
    bhk: int | None = Query(default=None, ge=1, le=20),
    furnishing: str | None = None,
    min_rent_paise: int | None = Query(default=None, ge=0),
    max_rent_paise: int | None = Query(default=None, ge=0),
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> ListingListResponse:
    return search_active_listings(
        db=db,
        city=city,
        locality=locality,
        bhk=bhk,
        furnishing=furnishing,
        min_rent_paise=min_rent_paise,
        max_rent_paise=max_rent_paise,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.get("/mine", response_model=list[ListingResponse])
def list_my_listings_endpoint(
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> list[ListingResponse]:
    return list_my_listings(db=db, actor=current_user)


@router.get("/{listing_id}", response_model=ListingResponse)
def get_listing_endpoint(
    listing_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ListingResponse:
    return get_listing_detail(db=db, listing_id=listing_id)


@router.patch("/{listing_id}", response_model=ListingResponse)
def update_listing_endpoint(
    listing_id: uuid.UUID,
    payload: ListingUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> ListingResponse:
    return update_listing(db=db, listing_id=listing_id, actor=current_user, payload=payload)


@router.post("/{listing_id}/moderate", response_model=ListingResponse)
def moderate_listing_endpoint(
    listing_id: uuid.UUID,
    payload: ListingModerationRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ListingResponse:
    return moderate_listing(db=db, listing_id=listing_id, admin_user=admin_user, payload=payload)
