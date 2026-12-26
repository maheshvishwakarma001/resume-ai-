import logging
from typing import Any
import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _headers() -> dict[str, str]:
    settings = get_settings()
    key = settings.SUPABASE_SECRET_KEY.strip()
    if not settings.SUPABASE_URL.strip() or not key or key == "YOUR_SUPABASE_SECRET_KEY":
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SECRET_KEY must be configured in backend/.env."
        )
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def check_supabase_connection() -> tuple[bool, str | None]:
    """Verify Supabase REST API connectivity using SUPABASE_SECRET_KEY."""
    settings = get_settings()
    try:
        headers = _headers()
        url = f"{settings.SUPABASE_URL.rstrip('/')}/rest/v1/"
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
        return True, None
    except Exception as exc:
        logger.warning("Supabase connectivity check failed: %s", exc.__class__.__name__)
        return False, str(exc)


def supabase_select(
    table: str, params: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    settings = get_settings()
    url = f"{settings.SUPABASE_URL.rstrip('/')}/rest/v1/{table}"
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(url, headers=_headers(), params=params or {"select": "*"})
        resp.raise_for_status()
        return resp.json()


def supabase_insert(table: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    settings = get_settings()
    url = f"{settings.SUPABASE_URL.rstrip('/')}/rest/v1/{table}"
    headers = {**_headers(), "Prefer": "return=representation"}
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        return resp.json()
