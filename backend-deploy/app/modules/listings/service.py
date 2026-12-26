import uuid
from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.property import Listing, Property, PropertyAddress
from app.modules.listings.schemas import (
    ListingCreateRequest,
    ListingListResponse,
    ListingModerationRequest,
    ListingPropertyInfo,
    ListingResponse,
    ListingUpdateRequest,
)
from app.modules.properties.service import get_property_for_actor


def to_listing_response(listing: Listing) -> ListingResponse:
    prop = listing.property
    addr = prop.address if prop else None
    return ListingResponse(
        id=listing.id,
        property_id=listing.property_id,
        created_by_id=listing.created_by_id,
        headline=listing.headline,
        description=listing.description,
        monthly_rent_paise=listing.monthly_rent_paise,
        security_deposit_paise=listing.security_deposit_paise,
        currency=listing.currency,
        status=listing.status,
        is_featured=listing.is_featured,
        property=ListingPropertyInfo(
            id=prop.id,
            title=prop.title,
            property_type=prop.property_type,
            bhk=prop.bhk,
            area_sqft=prop.area_sqft,
            furnishing=prop.furnishing,
            city=addr.city if addr else None,
            locality=addr.locality if addr else None,
            state=addr.state if addr else None,
            pincode=addr.pincode if addr else None,
        ),
    )


def create_listing(
    db: Session, actor: User, payload: ListingCreateRequest
) -> ListingResponse:
    prop = get_property_for_actor(db, payload.property_id, actor)
    listing = Listing(
        property_id=prop.id,
        created_by_id=actor.id,
        headline=payload.headline.strip(),
        description=payload.description.strip(),
        monthly_rent_paise=payload.monthly_rent_paise,
        security_deposit_paise=payload.security_deposit_paise,
        currency=payload.currency.upper(),
        status=payload.status,
    )
    db.add(listing)
    db.flush()

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="listings.created",
            resource_type="listing",
            resource_id=str(listing.id),
            metadata_json={"status": listing.status, "monthly_rent_paise": listing.monthly_rent_paise},
        )
    )
    db.commit()
    db.refresh(listing)
    return to_listing_response(listing)


def search_active_listings(
    db: Session,
    city: str | None = None,
    locality: str | None = None,
    bhk: int | None = None,
    furnishing: str | None = None,
    min_rent_paise: int | None = None,
    max_rent_paise: int | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> ListingListResponse:
    base_stmt = (
        select(Listing)
        .join(Property, Listing.property_id == Property.id)
        .outerjoin(PropertyAddress, Property.id == PropertyAddress.property_id)
        .where(Listing.status == "active")
    )

    if city:
        base_stmt = base_stmt.where(func.lower(PropertyAddress.city) == city.strip().lower())
    if locality:
        base_stmt = base_stmt.where(
            func.lower(PropertyAddress.locality).contains(locality.strip().lower())
        )
    if bhk is not None:
        base_stmt = base_stmt.where(Property.bhk == bhk)
    if furnishing:
        base_stmt = base_stmt.where(Property.furnishing == furnishing)
    if min_rent_paise is not None:
        base_stmt = base_stmt.where(Listing.monthly_rent_paise >= min_rent_paise)
    if max_rent_paise is not None:
        base_stmt = base_stmt.where(Listing.monthly_rent_paise <= max_rent_paise)
    if q:
        term = f"%{q.strip().lower()}%"
        base_stmt = base_stmt.where(
            or_(
                func.lower(Listing.headline).like(term),
                func.lower(Property.title).like(term),
                func.lower(PropertyAddress.locality).like(term),
                func.lower(PropertyAddress.city).like(term),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    offset = (page - 1) * page_size
    rows = db.scalars(
        base_stmt.options(joinedload(Listing.property).joinedload(Property.address))
        .order_by(Listing.created_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    return ListingListResponse(
        items=[to_listing_response(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def list_my_listings(db: Session, actor: User) -> list[ListingResponse]:
    stmt = (
        select(Listing)
        .options(joinedload(Listing.property).joinedload(Property.address))
        .where(Listing.created_by_id == actor.id)
        .order_by(Listing.created_at.desc())
    )
    rows = db.scalars(stmt).all()
    return [to_listing_response(r) for r in rows]


def get_listing_detail(db: Session, listing_id: uuid.UUID) -> ListingResponse:
    stmt = (
        select(Listing)
        .options(joinedload(Listing.property).joinedload(Property.address))
        .where(Listing.id == listing_id)
    )
    listing = db.scalar(stmt)
    if listing is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_found",
            message="Listing not found",
        )
    return to_listing_response(listing)


def update_listing(
    db: Session,
    listing_id: uuid.UUID,
    actor: User,
    payload: ListingUpdateRequest,
) -> ListingResponse:
    stmt = (
        select(Listing)
        .options(joinedload(Listing.property).joinedload(Property.address))
        .where(Listing.id == listing_id)
    )
    listing = db.scalar(stmt)
    if listing is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_found",
            message="Listing not found",
        )

    if listing.created_by_id != actor.id and actor.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="listing_access_denied",
            message="You do not have permission to modify this listing",
        )

    if payload.headline is not None:
        listing.headline = payload.headline.strip()
    if payload.description is not None:
        listing.description = payload.description.strip()
    if payload.monthly_rent_paise is not None:
        listing.monthly_rent_paise = payload.monthly_rent_paise
    if payload.security_deposit_paise is not None:
        listing.security_deposit_paise = payload.security_deposit_paise
    if payload.status is not None:
        listing.status = payload.status

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="listings.updated",
            resource_type="listing",
            resource_id=str(listing.id),
            metadata_json={"status": listing.status},
        )
    )
    db.commit()
    db.refresh(listing)
    return to_listing_response(listing)


def moderate_listing(
    db: Session,
    listing_id: uuid.UUID,
    admin_user: User,
    payload: ListingModerationRequest,
) -> ListingResponse:
    stmt = (
        select(Listing)
        .options(joinedload(Listing.property).joinedload(Property.address))
        .where(Listing.id == listing_id)
    )
    listing = db.scalar(stmt)
    if listing is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="listing_not_found",
            message="Listing not found",
        )

    listing.status = payload.status
    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action="listings.moderated",
            resource_type="listing",
            resource_id=str(listing.id),
            metadata_json={"status": payload.status, "reason": payload.reason},
        )
    )
    db.commit()
    db.refresh(listing)
    return to_listing_response(listing)
