import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import UserRole
from app.models.identity import User
from app.modules.auth.dependencies import require_roles
from app.modules.properties.schemas import (
    PropertyCreateRequest,
    PropertyResponse,
    PropertyUpdateRequest,
)
from app.modules.properties.service import (
    create_property,
    get_property_for_actor,
    list_my_properties,
    to_property_response,
    update_property,
)

router = APIRouter(prefix="/api/v1/properties", tags=["Properties"])


@router.post("", response_model=PropertyResponse, status_code=status.HTTP_201_CREATED)
def create_property_endpoint(
    payload: PropertyCreateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> PropertyResponse:
    return create_property(db=db, owner=current_user, payload=payload)


@router.get("", response_model=list[PropertyResponse])
def list_properties_endpoint(
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.BROKER, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> list[PropertyResponse]:
    return list_my_properties(db=db, owner=current_user)


@router.get("/{property_id}", response_model=PropertyResponse)
def get_property_endpoint(
    property_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.BROKER, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> PropertyResponse:
    prop = get_property_for_actor(db=db, property_id=property_id, actor=current_user)
    return to_property_response(prop)


@router.patch("/{property_id}", response_model=PropertyResponse)
def update_property_endpoint(
    property_id: uuid.UUID,
    payload: PropertyUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.LANDLORD, UserRole.BROKER)),
    db: Session = Depends(get_db),
) -> PropertyResponse:
    return update_property(db=db, property_id=property_id, actor=current_user, payload=payload)
