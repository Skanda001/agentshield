import logging

from fastapi import Depends, HTTPException, Request

from app.core.deps import get_current_agent, get_db
from app.core.rate_limit import _get_redis
from app.gateway.history import reserve
from app.gateway.identity import Denied, profile, verify
from app.gateway.mailbox import Mailbox
from app.gateway.registry import resolve

logger = logging.getLogger(__name__)


async def signed_agent(request: Request, agent=Depends(get_current_agent), db=Depends(get_db)):
    scope = f"{agent.tenant_id}:{agent.id}"
    try:
        item = profile(agent.tenant_id, agent.id)
        await verify(item, request.headers, await request.body(), scope, Mailbox(db), request.url.path)
        request.state.profile = item
        return agent
    except Denied as exc:
        raise HTTPException(403, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Signature verification unavailable") from exc


async def authorize(request, agent, payload):
    if "workspace:owner" in agent.scopes:
        raise HTTPException(403, "Use an agent key for tool calls")
    if "managed" in agent.scopes and "use:" + payload.tool not in agent.scopes:
        raise HTTPException(403, "Tool not granted to this agent")
    scope = f"{agent.tenant_id}:{agent.id}"
    try:
        item = getattr(request.state, "profile", None)
        if item is None:
            return
        redis = await _get_redis()
        rule = resolve(item, payload, agent.scopes)
        return await reserve(redis, scope, item, rule, payload.tool)
    except Denied as exc:
        logger.warning("Decision rejected for %s: %s", scope, exc)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Decision guard unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Decision guard unavailable") from exc
