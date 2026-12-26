import uuid
from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.permissions import UserRole
from app.models.ai import AIConversation, AIMessage, AIPendingAction, AIUsageLog
from app.models.audit import AuditLog
from app.models.identity import User
from app.modules.ai.permissions import AIAgentType, ensure_agent_access
from app.modules.ai.prompts.templates import AGENT_PROMPTS
from app.modules.ai.provider import AIProviderAdapter, get_ai_provider_adapter
from app.modules.ai.schemas import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIPendingActionResponse,
    AIUsageLogResponse,
)


def run_ai_analysis(
    db: Session,
    user: User,
    payload: AIAnalyzeRequest,
    adapter: AIProviderAdapter | None = None,
) -> AIAnalyzeResponse:
    """Execute a permission-checked AI request, log usage, and optionally gate consequential actions."""
    ensure_agent_access(UserRole(user.role), payload.agent_type)
    provider_adapter = adapter or get_ai_provider_adapter()

    system_prompt = AGENT_PROMPTS[payload.agent_type]
    try:
        ai_resp = provider_adapter.generate(system_prompt=system_prompt, user_prompt=payload.prompt)
    except RuntimeError as exc:
        raise AppException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="ai_provider_not_configured",
            message=str(exc),
        )
    except Exception as exc:
        db.add(
            AIUsageLog(
                user_id=user.id,
                agent_type=payload.agent_type.value,
                provider="unknown",
                model="unknown",
                status="failed",
            )
        )
        db.commit()
        raise AppException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="ai_provider_error",
            message=f"AI request failed: {exc.__class__.__name__}",
        )

    conv = AIConversation(
        user_id=user.id,
        agent_type=payload.agent_type.value,
        title=payload.prompt[:100],
    )
    db.add(conv)
    db.flush()

    db.add(AIMessage(conversation_id=conv.id, role="user", content=payload.prompt))
    db.add(AIMessage(conversation_id=conv.id, role="assistant", content=ai_resp.content))
    db.add(
        AIUsageLog(
            user_id=user.id,
            agent_type=payload.agent_type.value,
            provider=ai_resp.provider,
            model=ai_resp.model,
            prompt_tokens=ai_resp.prompt_tokens,
            completion_tokens=ai_resp.completion_tokens,
            status="success",
        )
    )

    pending_action_id: uuid.UUID | None = None
    if payload.propose_action:
        pending = AIPendingAction(
            user_id=user.id,
            agent_type=payload.agent_type.value,
            action_type=payload.action_type or "review_recommendation",
            resource_type=payload.resource_type or "general",
            resource_id=payload.resource_id,
            payload_json={"recommendation": ai_resp.content},
            status="pending_approval",
        )
        db.add(pending)
        db.flush()
        pending_action_id = pending.id

    db.add(
        AuditLog(
            actor_id=user.id,
            action=f"ai.{payload.agent_type.value}",
            resource_type=payload.resource_type or "ai_conversation",
            resource_id=payload.resource_id or str(conv.id),
            metadata_json={"provider": ai_resp.provider, "model": ai_resp.model},
        )
    )
    db.commit()

    return AIAnalyzeResponse(
        conversation_id=conv.id,
        agent_type=payload.agent_type,
        provider=ai_resp.provider,
        model=ai_resp.model,
        content=ai_resp.content,
        pending_action_id=pending_action_id,
    )


def list_pending_actions(db: Session, user: User) -> list[AIPendingActionResponse]:
    rows = db.scalars(
        select(AIPendingAction)
        .where(AIPendingAction.user_id == user.id)
        .order_by(AIPendingAction.created_at.desc())
    ).all()
    return [
        AIPendingActionResponse(
            id=r.id,
            agent_type=r.agent_type,
            action_type=r.action_type,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            payload_json=r.payload_json,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


def decide_pending_action(
    db: Session,
    action_id: uuid.UUID,
    user: User,
    decision: str,
) -> AIPendingActionResponse:
    action = db.get(AIPendingAction, action_id)
    if action is None or action.user_id != user.id:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="pending_action_not_found",
            message="Pending AI action not found",
        )
    if action.status != "pending_approval":
        raise AppException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="action_already_decided",
            message=f"Action is already {action.status}",
        )

    action.status = decision
    db.add(
        AuditLog(
            actor_id=user.id,
            action=f"ai.pending_action_{decision}",
            resource_type="ai_pending_action",
            resource_id=str(action.id),
        )
    )
    db.commit()
    db.refresh(action)
    return AIPendingActionResponse(
        id=action.id,
        agent_type=action.agent_type,
        action_type=action.action_type,
        resource_type=action.resource_type,
        resource_id=action.resource_id,
        payload_json=action.payload_json,
        status=action.status,
        created_at=action.created_at,
    )


def list_ai_usage(db: Session, user: User) -> list[AIUsageLogResponse]:
    rows = db.scalars(
        select(AIUsageLog)
        .where(AIUsageLog.user_id == user.id)
        .order_by(AIUsageLog.created_at.desc())
        .limit(50)
    ).all()
    return [
        AIUsageLogResponse(
            id=r.id,
            agent_type=r.agent_type,
            provider=r.provider,
            model=r.model,
            prompt_tokens=r.prompt_tokens,
            completion_tokens=r.completion_tokens,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]
