from enum import StrEnum


class UserRole(StrEnum):
    """Supported platform roles in RentSafe."""

    TENANT = "tenant"
    LANDLORD = "landlord"
    BROKER = "broker"
    PROPERTY_MANAGER = "property_manager"
    ADMIN = "admin"


ROLE_HIERARCHY: dict[UserRole, set[str]] = {
    UserRole.TENANT: {
        "listings:read",
        "saved_listings:manage",
        "enquiries:create",
        "visits:request",
        "applications:create",
        "agreements:review",
        "tenancies:read_own",
        "inspections:acknowledge",
        "payments:read_own",
        "maintenance:create",
    },
    UserRole.LANDLORD: {
        "properties:manage",
        "listings:manage",
        "enquiries:read",
        "visits:manage",
        "applications:review",
        "agreements:manage",
        "tenancies:manage",
        "inspections:manage",
        "payments:manage",
        "deposits:manage",
        "settlements:manage",
        "maintenance:manage",
        "analytics:read_own",
    },
    UserRole.BROKER: {
        "properties:read_assigned",
        "listings:manage_assigned",
        "enquiries:manage",
        "visits:manage",
        "applications:track",
        "analytics:read_own",
    },
    UserRole.PROPERTY_MANAGER: {
        "properties:read_assigned",
        "tenancies:manage_assigned",
        "inspections:manage",
        "maintenance:manage",
        "payments:read_assigned",
    },
    UserRole.ADMIN: {"*"},
}


def has_permission(role: UserRole, permission: str) -> bool:
    """Check whether a role grants a given permission."""
    perms = ROLE_HIERARCHY.get(role, set())
    return "*" in perms or permission in perms
