import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.audit import AuditLog, Notification
from app.models.identity import User
from app.models.maintenance import (
    MaintenanceRequest,
    MaintenanceUpdate,
    Vendor,
    WorkOrder,
)
from app.models.tenancy import Tenancy
from app.modules.auth.dependencies import get_current_user, require_roles
from app.modules.maintenance.schemas import (
    MaintenanceRequestCreate,
    MaintenanceRequestResponse,
    MaintenanceUpdateCreate,
    MaintenanceUpdateResponse,
    VendorCreate,
    VendorResponse,
    WorkOrderCreate,
    WorkOrderResponse,
    WorkOrderUpdate,
)
from app.modules.tenancies.router import get_tenancy_for_participant

router = APIRouter(prefix="/api/v1/maintenance", tags=["Maintenance"])


def _to_request_response(req: MaintenanceRequest) -> MaintenanceRequestResponse:
    return MaintenanceRequestResponse(
        id=req.id,
        tenancy_id=req.tenancy_id,
        property_id=req.property_id,
        reported_by_id=req.reported_by_id,
        title=req.title,
        description=req.description,
        category=req.category,
        priority=req.priority,
        status=req.status,
        created_at=req.created_at,
        updates=[
            MaintenanceUpdateResponse(
                id=u.id,
                author_id=u.author_id,
                message=u.message,
                status_snapshot=u.status_snapshot,
                created_at=u.created_at,
            )
            for u in req.updates
        ],
        work_orders=[
            WorkOrderResponse(
                id=w.id,
                request_id=w.request_id,
                vendor_id=w.vendor_id,
                estimated_cost_paise=w.estimated_cost_paise,
                actual_cost_paise=w.actual_cost_paise,
                currency=w.currency,
                status=w.status,
                notes=w.notes,
                created_at=w.created_at,
            )
            for w in req.work_orders
        ],
    )


def _load_request(db: Session, request_id: uuid.UUID) -> MaintenanceRequest:
    req = db.scalar(
        select(MaintenanceRequest)
        .options(
            joinedload(MaintenanceRequest.updates),
            joinedload(MaintenanceRequest.work_orders),
        )
        .where(MaintenanceRequest.id == request_id)
    )
    if req is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="maintenance_request_not_found",
            message="Maintenance request not found",
        )
    return req


@router.post(
    "/requests",
    response_model=MaintenanceRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_maintenance_request(
    payload: MaintenanceRequestCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaintenanceRequestResponse:
    tenancy = get_tenancy_for_participant(db, payload.tenancy_id, current_user)
    req = MaintenanceRequest(
        tenancy_id=tenancy.id,
        property_id=tenancy.property_id,
        reported_by_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category,
        priority=payload.priority,
        status="open",
    )
    db.add(req)
    db.flush()

    recipient_id = (
        tenancy.landlord_id if current_user.id == tenancy.tenant_id else tenancy.tenant_id
    )
    db.add(
        Notification(
            user_id=recipient_id,
            title="New maintenance request",
            body=f"{req.title} ({req.priority} priority).",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="maintenance.request_created",
            resource_type="maintenance_request",
            resource_id=str(req.id),
        )
    )
    db.commit()
    return _to_request_response(_load_request(db, req.id))


@router.get("/requests", response_model=list[MaintenanceRequestResponse])
def list_maintenance_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MaintenanceRequestResponse]:
    tenancy_ids = db.scalars(
        select(Tenancy.id).where(
            or_(
                Tenancy.landlord_id == current_user.id,
                Tenancy.tenant_id == current_user.id,
            )
        )
    ).all()
    if not tenancy_ids:
        return []
    rows = (
        db.scalars(
            select(MaintenanceRequest)
            .options(
                joinedload(MaintenanceRequest.updates),
                joinedload(MaintenanceRequest.work_orders),
            )
            .where(MaintenanceRequest.tenancy_id.in_(tenancy_ids))
            .order_by(MaintenanceRequest.created_at.desc())
        )
        .unique()
        .all()
    )
    return [_to_request_response(r) for r in rows]


@router.post("/requests/{request_id}/updates", response_model=MaintenanceRequestResponse)
def add_maintenance_update(
    request_id: uuid.UUID,
    payload: MaintenanceUpdateCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaintenanceRequestResponse:
    req = _load_request(db, request_id)
    tenancy = get_tenancy_for_participant(db, req.tenancy_id, current_user)
    if payload.status is not None:
        if (
            current_user.id != tenancy.landlord_id
            and current_user.role not in {UserRole.PROPERTY_MANAGER.value, UserRole.ADMIN.value}
        ):
            raise AppException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="landlord_only_status_update",
                message="Only the landlord or property manager can change request status",
            )
        req.status = payload.status

    db.add(
        MaintenanceUpdate(
            request_id=req.id,
            author_id=current_user.id,
            message=payload.message.strip(),
            status_snapshot=req.status,
        )
    )
    db.commit()
    return _to_request_response(_load_request(db, req.id))


@router.post("/vendors", response_model=VendorResponse, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> VendorResponse:
    vendor = Vendor(
        owner_id=current_user.id,
        name=payload.name.strip(),
        category=payload.category,
        phone=payload.phone.strip(),
        city=payload.city.strip() if payload.city else None,
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return VendorResponse(
        id=vendor.id,
        owner_id=vendor.owner_id,
        name=vendor.name,
        category=vendor.category,
        phone=vendor.phone,
        city=vendor.city,
        created_at=vendor.created_at,
    )


@router.get("/vendors", response_model=list[VendorResponse])
def list_vendors(
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> list[VendorResponse]:
    rows = db.scalars(
        select(Vendor)
        .where(Vendor.owner_id == current_user.id)
        .order_by(Vendor.created_at.desc())
    ).all()
    return [
        VendorResponse(
            id=v.id,
            owner_id=v.owner_id,
            name=v.name,
            category=v.category,
            phone=v.phone,
            city=v.city,
            created_at=v.created_at,
        )
        for v in rows
    ]


@router.post(
    "/requests/{request_id}/work-orders",
    response_model=WorkOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_work_order(
    request_id: uuid.UUID,
    payload: WorkOrderCreate,
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> WorkOrderResponse:
    req = _load_request(db, request_id)
    tenancy = get_tenancy_for_participant(db, req.tenancy_id, current_user)
    if (
        current_user.id != tenancy.landlord_id
        and current_user.role not in {UserRole.PROPERTY_MANAGER.value, UserRole.ADMIN.value}
    ):
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="work_order_forbidden",
            message="You do not have permission to assign work orders for this property",
        )

    vendor = db.get(Vendor, payload.vendor_id)
    if vendor is None or (
        vendor.owner_id != current_user.id and current_user.role != UserRole.ADMIN.value
    ):
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="vendor_not_found",
            message="Vendor not found",
        )

    wo = WorkOrder(
        request_id=req.id,
        vendor_id=vendor.id,
        assigned_by_id=current_user.id,
        estimated_cost_paise=payload.estimated_cost_paise,
        currency="INR",
        status="assigned",
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(wo)
    req.status = "in_progress"
    db.flush()

    db.add(
        Notification(
            user_id=tenancy.tenant_id,
            title="Maintenance vendor assigned",
            body=f"{vendor.name} has been assigned to: {req.title}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="maintenance.work_order_assigned",
            resource_type="work_order",
            resource_id=str(wo.id),
        )
    )
    db.commit()
    db.refresh(wo)
    return WorkOrderResponse(
        id=wo.id,
        request_id=wo.request_id,
        vendor_id=wo.vendor_id,
        estimated_cost_paise=wo.estimated_cost_paise,
        actual_cost_paise=wo.actual_cost_paise,
        currency=wo.currency,
        status=wo.status,
        notes=wo.notes,
        created_at=wo.created_at,
    )


@router.patch("/work-orders/{work_order_id}", response_model=WorkOrderResponse)
def update_work_order(
    work_order_id: uuid.UUID,
    payload: WorkOrderUpdate,
    current_user: User = Depends(
        require_roles(UserRole.LANDLORD, UserRole.PROPERTY_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> WorkOrderResponse:
    wo = db.get(WorkOrder, work_order_id)
    if wo is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="work_order_not_found",
            message="Work order not found",
        )
    req = _load_request(db, wo.request_id)
    tenancy = get_tenancy_for_participant(db, req.tenancy_id, current_user)

    wo.status = payload.status
    if payload.actual_cost_paise is not None:
        wo.actual_cost_paise = payload.actual_cost_paise
    if payload.notes is not None:
        wo.notes = payload.notes.strip() or None

    if payload.status == "completed":
        req.status = "resolved"
        db.add(
            Notification(
                user_id=tenancy.tenant_id,
                title="Maintenance request resolved",
                body=f"Work order completed for: {req.title}.",
            )
        )

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action=f"maintenance.work_order_{payload.status}",
            resource_type="work_order",
            resource_id=str(wo.id),
            metadata_json={"actual_cost_paise": wo.actual_cost_paise},
        )
    )
    db.commit()
    db.refresh(wo)
    return WorkOrderResponse(
        id=wo.id,
        request_id=wo.request_id,
        vendor_id=wo.vendor_id,
        estimated_cost_paise=wo.estimated_cost_paise,
        actual_cost_paise=wo.actual_cost_paise,
        currency=wo.currency,
        status=wo.status,
        notes=wo.notes,
        created_at=wo.created_at,
    )
