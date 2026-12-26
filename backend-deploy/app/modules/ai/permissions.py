from enum import StrEnum
from fastapi import status

from app.core.exceptions import AppException
from app.core.permissions import UserRole


class AIAgentType(StrEnum):
    AGREEMENT_INTELLIGENCE = "agreement_intelligence"
    LISTING_INTELLIGENCE = "listing_intelligence"
    MAINTENANCE_COORDINATOR = "maintenance_coordinator"
    INSPECTION_ASSISTANT = "inspection_assistant"
    SETTLEMENT_ASSISTANT = "settlement_assistant"
    BROKER_PRODUCTIVITY = "broker_productivity"
    TENANT_ASSISTANT = "tenant_assistant"
    LANDLORD_ASSISTANT = "landlord_assistant"


AGENT_ALLOWED_ROLES: dict[AIAgentType, set[UserRole]] = {
    AIAgentType.AGREEMENT_INTELLIGENCE: {
        UserRole.TENANT,
        UserRole.LANDLORD,
        UserRole.BROKER,
        UserRole.ADMIN,
    },
    AIAgentType.LISTING_INTELLIGENCE: {
        UserRole.LANDLORD,
        UserRole.BROKER,
        UserRole.ADMIN,
    },
    AIAgentType.MAINTENANCE_COORDINATOR: {
        UserRole.TENANT,
        UserRole.LANDLORD,
        UserRole.PROPERTY_MANAGER,
        UserRole.ADMIN,
    },
    AIAgentType.INSPECTION_ASSISTANT: {
        UserRole.TENANT,
        UserRole.LANDLORD,
        UserRole.PROPERTY_MANAGER,
        UserRole.ADMIN,
    },
    AIAgentType.SETTLEMENT_ASSISTANT: {
        UserRole.TENANT,
        UserRole.LANDLORD,
        UserRole.ADMIN,
    },
    AIAgentType.BROKER_PRODUCTIVITY: {
        UserRole.BROKER,
        UserRole.ADMIN,
    },
    AIAgentType.TENANT_ASSISTANT: {
        UserRole.TENANT,
        UserRole.ADMIN,
    },
    AIAgentType.LANDLORD_ASSISTANT: {
        UserRole.LANDLORD,
        UserRole.PROPERTY_MANAGER,
        UserRole.ADMIN,
    },
}


def ensure_agent_access(role: UserRole, agent_type: AIAgentType) -> None:
    """Enforce role-based access to a specific RentSafe AI agent."""
    allowed = AGENT_ALLOWED_ROLES.get(agent_type, set())
    if role not in allowed:
        raise AppException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ai_agent_forbidden",
            message=f"Role '{role.value}' is not authorized to use {agent_type.value}",
        )
