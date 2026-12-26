import logging
from redis import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def get_redis_client() -> Redis:
    """Create a Redis client from REDIS_URL."""
    return Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2)


def check_redis_connection() -> tuple[bool, str | None]:
    """Test Redis connectivity with PING."""
    try:
        client = get_redis_client()
        client.ping()
        return True, None
    except Exception as exc:
        logger.warning("Redis connectivity check failed: %s", exc.__class__.__name__)
        return False, str(exc.__class__.__name__)
