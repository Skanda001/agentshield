import logging

from fastapi import HTTPException

from app.core.rate_limit import _get_redis
from app.gateway.history import reserve
from app.gateway.identity import Denied, profile, verify
from app.gateway.registry import resolve

logger = logging.getLogger(__name__)


async def authorize(request, agent, payload):
    if "workspace:owner" in agent.scopes:
        raise HTTPException(403, "Use an agent key for tool calls")
    if "managed" in agent.scopes and "use:" + payload.tool not in agent.scopes:
        raise HTTPException(403, "Tool not granted to this agent")
    scope = f"{agent.tenant_id}:{agent.id}"
    try:
        item = profile(agent.tenant_id, agent.id)
        if item is None:
            if "x-shield-signature" in request.headers:
                raise Denied("Signing is not configured on this gateway")
            return
        redis = await _get_redis()
        await verify(item, request.headers, await request.body(), scope, redis)
        rule = resolve(item, payload, agent.scopes)
        return await reserve(redis, scope, item, rule, payload.tool)
    except Denied as exc:
        logger.warning("Decision rejected for %s: %s", scope, exc)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Decision guard unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Decision guard unavailable") from exc
