import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.identity import User
from app.modules.ai.schemas import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIHealthResponse,
    AIPendingActionDecisionRequest,
    AIPendingActionResponse,
    AIUsageLogResponse,
)
from app.modules.ai.service import (
    decide_pending_action,
    list_ai_usage,
    list_pending_actions,
    run_ai_analysis,
)
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/v1/ai", tags=["AI"])


@router.get("/status", response_model=AIHealthResponse)
def ai_status() -> AIHealthResponse:
    """Report whether the backend AI provider is configured (never exposes keys)."""
    settings = get_settings()
    provider = settings.AI_MODEL_PROVIDER.strip()
    api_key = settings.AI_MODEL_API_KEY.strip()
    configured = bool(
        provider == "local"
        or (provider and api_key and api_key != "YOUR_EXISTING_ROTATED_KEY")
    )
    return AIHealthResponse(
        configured=configured,
        provider=provider or None,
        model=settings.AI_MODEL_NAME.strip() or None,
    )


@router.post("/analyze", response_model=AIAnalyzeResponse)
def analyze_endpoint(
    payload: AIAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIAnalyzeResponse:
    return run_ai_analysis(db=db, user=current_user, payload=payload)


@router.get("/pending-actions", response_model=list[AIPendingActionResponse])
def list_pending_actions_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AIPendingActionResponse]:
    return list_pending_actions(db=db, user=current_user)


@router.post("/pending-actions/{action_id}/decide", response_model=AIPendingActionResponse)
def decide_pending_action_endpoint(
    action_id: uuid.UUID,
    payload: AIPendingActionDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIPendingActionResponse:
    return decide_pending_action(
        db=db,
        action_id=action_id,
        user=current_user,
        decision=payload.decision,
    )


@router.get("/usage", response_model=list[AIUsageLogResponse])
def list_usage_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AIUsageLogResponse]:
    return list_ai_usage(db=db, user=current_user)
