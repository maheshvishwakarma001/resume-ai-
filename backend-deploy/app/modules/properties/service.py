import uuid
from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog
from app.models.identity import User
from app.models.property import Property, PropertyAddress
from app.modules.properties.schemas import (
    PropertyAddressResponse,
    PropertyCreateRequest,
    PropertyResponse,
    PropertyUpdateRequest,
)


def to_property_response(prop: Property) -> PropertyResponse:
    addr = prop.address
    return PropertyResponse(
        id=prop.id,
        owner_id=prop.owner_id,
        title=prop.title,
        property_type=prop.property_type,
        bhk=prop.bhk,
        area_sqft=prop.area_sqft,
        furnishing=prop.furnishing,
        verification_status=prop.verification_status,
        address=(
            PropertyAddressResponse(
                id=addr.id,
                line1=addr.line1,
                locality=addr.locality,
                city=addr.city,
                state=addr.state,
                pincode=addr.pincode,
            )
            if addr
            else None
        ),
    )


def create_property(
    db: Session, owner: User, payload: PropertyCreateRequest
) -> PropertyResponse:
    prop = Property(
        owner_id=owner.id,
        title=payload.title.strip(),
        property_type=payload.property_type,
        bhk=payload.bhk,
        area_sqft=payload.area_sqft,
        furnishing=payload.furnishing,
        verification_status="pending",
    )
    prop.address = PropertyAddress(
        line1=payload.address.line1.strip(),
        locality=payload.address.locality.strip(),
        city=payload.address.city.strip(),
        state=payload.address.state.strip(),
        pincode=payload.address.pincode.strip(),
    )
    db.add(prop)
    db.flush()

    db.add(
        AuditLog(
            actor_id=owner.id,
            action="properties.created",
            resource_type="property",
            resource_id=str(prop.id),
            metadata_json={"city": prop.address.city, "property_type": prop.property_type},
        )
    )
    db.commit()
    db.refresh(prop)
    return to_property_response(prop)


def list_my_properties(db: Session, owner: User) -> list[PropertyResponse]:
    stmt = (
        select(Property)
        .options(selectinload(Property.address))
        .where(Property.owner_id == owner.id)
        .order_by(Property.created_at.desc())
    )
    props = db.scalars(stmt).all()
    return [to_property_response(p) for p in props]


def get_property_for_actor(
    db: Session, property_id: uuid.UUID, actor: User
) -> Property:
    stmt = (
        select(Property)
        .options(selectinload(Property.address))
        .where(Property.id == property_id)
    )
    prop = db.scalar(stmt)
    if prop is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="property_not_found",
            message="Property not found",
        )
    if prop.owner_id != actor.id and actor.role != UserRole.ADMIN.value:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="property_access_denied",
            message="You do not have access to this property",
        )
    return prop


def update_property(
    db: Session,
    property_id: uuid.UUID,
    actor: User,
    payload: PropertyUpdateRequest,
) -> PropertyResponse:
    prop = get_property_for_actor(db, property_id, actor)
    if payload.title is not None:
        prop.title = payload.title.strip()
    if payload.bhk is not None:
        prop.bhk = payload.bhk
    if payload.area_sqft is not None:
        prop.area_sqft = payload.area_sqft
    if payload.furnishing is not None:
        prop.furnishing = payload.furnishing

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="properties.updated",
            resource_type="property",
            resource_id=str(prop.id),
        )
    )
    db.commit()
    db.refresh(prop)
    return to_property_response(prop)
