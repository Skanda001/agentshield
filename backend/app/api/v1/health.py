"""Health check endpoint."""

import asyncio
import os

from fastapi import APIRouter, Response
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.rate_limit import _get_redis
from app.db.session import AsyncSessionLocal
from app.detection.injection.monitor import mode

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "agentshield", "injection_classifier": mode()}


@router.get("/ready")
async def ready(response: Response):
    """Check mandatory dependencies without revealing connection details."""
    response.headers["Cache-Control"] = "no-store"
    try:
        async with asyncio.timeout(4):
            async with AsyncSessionLocal() as db:
                await db.execute(text("SELECT slot FROM playground_state LIMIT 0"))
                if await db.scalar(text("SHOW transaction_read_only")) != "off":
                    raise RuntimeError("Read-only database")
            if os.getenv("AGENTSHIELD_PROFILES"):
                pool = await _get_redis()
                if pool is None or not await pool.ping():
                    raise RuntimeError("Signing store unavailable")
            if mode() == "unavailable":
                raise RuntimeError("Missing model")
    except (TimeoutError, SQLAlchemyError, RedisError, RuntimeError, OSError):
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ready", "injection_classifier": mode(), "playground": "postgresql"}
