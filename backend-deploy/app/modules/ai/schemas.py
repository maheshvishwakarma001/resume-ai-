from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, Field

from app.modules.ai.permissions import AIAgentType


class AIHealthResponse(BaseModel):
    configured: bool
    provider: str | None
    model: str | None


class AIAnalyzeRequest(BaseModel):
    agent_type: AIAgentType
    prompt: str = Field(..., min_length=3, max_length=4000)
    resource_type: str | None = Field(default=None, max_length=64)
    resource_id: str | None = Field(default=None, max_length=64)
    propose_action: bool = False
    action_type: str | None = Field(default=None, max_length=64)


class AIAnalyzeResponse(BaseModel):
    conversation_id: uuid.UUID
    agent_type: AIAgentType
    provider: str
    model: str
    content: str
    pending_action_id: uuid.UUID | None = None


class AIPendingActionResponse(BaseModel):
    id: uuid.UUID
    agent_type: str
    action_type: str
    resource_type: str
    resource_id: str | None
    payload_json: dict
    status: str
    created_at: datetime


class AIPendingActionDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class AIUsageLogResponse(BaseModel):
    id: uuid.UUID
    agent_type: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    status: str
    created_at: datetime
