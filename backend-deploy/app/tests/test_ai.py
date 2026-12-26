import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.exceptions import AppException
from app.models.audit import AuditLog
from app.models.identity import User
from app.modules.ai.permissions import AIAgentType
from app.modules.ai.provider import AIResponse, LocalRuleBasedAdapter, UnconfiguredAIAdapter
from app.modules.ai.schemas import AIAnalyzeRequest
from app.modules.ai.service import (
    decide_pending_action,
    list_ai_usage,
    list_pending_actions,
    run_ai_analysis,
)
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import register_user


class FakeAIAdapter:
    def generate(self, system_prompt: str, user_prompt: str) -> AIResponse:
        assert "untrusted data" in system_prompt.lower()
        return AIResponse(
            provider="fake-provider",
            model="fake-model-1",
            content=f"Analyzed: {user_prompt[:40]}",
            prompt_tokens=25,
            completion_tokens=15,
        )


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _create_user(db: Session, email: str, role: str) -> User:
    tokens = register_user(
        db,
        RegisterRequest(
            email=email,
            password="StrongPassword#123",
            full_name=email.split("@")[0].title(),
            role=role,  # type: ignore[arg-type]
        ),
    )
    user = db.get(User, tokens.user.id)
    assert user is not None
    return user


def test_ai_permissions_usage_logging_and_human_approval_gate(db_session: Session) -> None:
    tenant = _create_user(db_session, "tenant_ai@rentsafe.in", "tenant")
    landlord = _create_user(db_session, "landlord_ai@rentsafe.in", "landlord")

    # Tenant cannot invoke broker_productivity
    with pytest.raises(AppException) as forbidden:
        run_ai_analysis(
            db_session,
            tenant,
            AIAnalyzeRequest(
                agent_type=AIAgentType.BROKER_PRODUCTIVITY,
                prompt="Summarize my broker pipeline",
            ),
            adapter=FakeAIAdapter(),
        )
    assert forbidden.value.status_code == 403

    # Landlord invokes settlement assistant with propose_action=True -> gated by pending action
    resp = run_ai_analysis(
        db_session,
        landlord,
        AIAnalyzeRequest(
            agent_type=AIAgentType.SETTLEMENT_ASSISTANT,
            prompt="Draft a move-out settlement summary for ₹5,000 cleaning.",
            resource_type="settlement",
            propose_action=True,
            action_type="propose_settlement_draft",
        ),
        adapter=FakeAIAdapter(),
    )
    assert resp.provider == "fake-provider"
    assert resp.pending_action_id is not None

    usage = list_ai_usage(db_session, landlord)
    assert len(usage) == 1
    assert usage[0].prompt_tokens == 25

    pending = list_pending_actions(db_session, landlord)
    assert len(pending) == 1
    assert pending[0].status == "pending_approval"

    decided = decide_pending_action(db_session, pending[0].id, landlord, "approved")
    assert decided.status == "approved"

    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "ai.pending_action_approved")
    )
    assert audit is not None


def test_unconfigured_ai_provider_returns_503(db_session: Session) -> None:
    tenant = _create_user(db_session, "tenant_unconf@rentsafe.in", "tenant")
    with pytest.raises(AppException) as exc:
        run_ai_analysis(
            db_session,
            tenant,
            AIAnalyzeRequest(
                agent_type=AIAgentType.TENANT_ASSISTANT,
                prompt="Explain my security deposit rules.",
            ),
            adapter=UnconfiguredAIAdapter(),
        )
    assert exc.value.status_code == 503


def test_local_rule_based_adapter_classifies_maintenance(db_session: Session) -> None:
    tenant = _create_user(db_session, "tenant_local_ai@rentsafe.in", "tenant")
    resp = run_ai_analysis(
        db_session,
        tenant,
        AIAnalyzeRequest(
            agent_type=AIAgentType.MAINTENANCE_COORDINATOR,
            prompt="Kitchen sink pipe is leaking badly",
        ),
        adapter=LocalRuleBasedAdapter(),
    )
    assert resp.provider == "local"
    assert "plumbing" in resp.content.lower()
