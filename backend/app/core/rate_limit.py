"""Redis fixed-window limits with a bounded local fallback."""
import logging
from collections.abc import Callable, Coroutine
from typing import Any

import redis.asyncio as aioredis
from fastapi import HTTPException, Request, status

from app.core.config import settings
from app.core.local_limit import permitted

logger = logging.getLogger(__name__)

# Module-level pool — created once at first use
_pool: aioredis.Redis | None = None


async def _get_redis() -> aioredis.Redis | None:
    """Return the shared Redis connection; return None on connection failure."""
    global _pool
    if _pool is None:
        try:
            _pool = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
        except Exception as exc:
            logger.warning("rate_limit: Redis pool creation failed — using local limit: %s", exc)
            return None
    return _pool


def rate_limit(
    key_prefix: str, max_calls: int, window_seconds: int
) -> Callable[[Request], Coroutine[Any, Any, None]]:
    """Return a FastAPI dependency that enforces a fixed-window rate limit.

    Key  : ``rl:{key_prefix}:{client_ip}``
    Uses : Redis INCR + EXPIRE (atomic enough for a soft limit).
    On Redis failure: enforce a per-worker limit.

    Args:
        key_prefix: Logical name for the limit (e.g. "token", "decide").
        max_calls: Maximum requests allowed in the window.
        window_seconds: Length of the fixed window in seconds.
    """
    async def _dependency(request: Request) -> None:
        # Let the ASGI server resolve forwarded addresses from trusted proxies.
        client_ip = request.client.host if request.client else "unknown"
        redis = await _get_redis()
        redis_key = f"rl:{key_prefix}:{client_ip}"
        try:
            if redis is None:
                raise ConnectionError("No Redis pool")
            count = await redis.eval(
                "local n=redis.call('INCR',KEYS[1]); "
                "if redis.call('TTL',KEYS[1])<0 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n",
                1, redis_key, window_seconds,
            )
            if count > max_calls:
                # Read the remaining TTL so we can report it in Retry-After
                ttl = await redis.ttl(redis_key)
                retry_after = max(ttl, 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Rate limit exceeded: max {max_calls} requests "
                        f"per {window_seconds}s. Retry after {retry_after}s."
                    ),
                    headers={"Retry-After": str(retry_after)},
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Redis unavailable, using local limit: %s", type(exc).__name__)
            if not permitted(redis_key, max_calls, window_seconds):
                raise HTTPException(status_code=429, detail="Local rate limit exceeded") from exc

    return _dependency
