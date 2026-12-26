from app.core.permissions import UserRole, has_permission
from app.core.security import create_access_token, decode_token, hash_password, verify_password
from app.main import app
from app.modules.ai.router import ai_status


def test_app_routes_registered() -> None:
    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/health" in paths
    assert "/api/v1/health/db" in paths
    assert "/api/v1/health/redis" in paths
    assert "/api/v1/ai/status" in paths


def test_health_handler() -> None:
    health_route = next(r for r in app.routes if getattr(r, "path", None) == "/api/v1/health")
    data = health_route.endpoint()
    assert data["status"] == "ok"
    assert data["app"] == "RentSafe"


def test_ai_status_never_exposes_key() -> None:
    result = ai_status()
    assert "api_key" not in str(result.model_dump()).lower()


def test_argon2_password_hashing_and_jwt() -> None:
    hashed = hash_password("RentSafe#2026")
    assert hashed != "RentSafe#2026"
    assert verify_password("RentSafe#2026", hashed) is True
    assert verify_password("wrong-password", hashed) is False

    token = create_access_token("user-123", {"role": UserRole.TENANT.value})
    claims = decode_token(token)
    assert claims["sub"] == "user-123"
    assert claims["role"] == "tenant"


def test_role_permissions() -> None:
    assert has_permission(UserRole.TENANT, "listings:read") is True
    assert has_permission(UserRole.TENANT, "properties:manage") is False
    assert has_permission(UserRole.LANDLORD, "properties:manage") is True
    assert has_permission(UserRole.ADMIN, "anything:here") is True
