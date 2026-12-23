"""HTTP endpoints for tenants and agents."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_agent, get_db
from app.core.rate_limit import rate_limit
from app.core.security import create_agent_token
from app.gateway.identity import session_key
from app.schemas.agent import (
    AgentCreate,
    AgentCreateResponse,
    AgentOut,
    AgentTokenRequest,
    AgentTokenResponse,
    TenantCreate,
    TenantOut,
)
from app.services import agent_registry as registry

router = APIRouter(tags=["agents"])


def _require_demo_mode() -> None:
    """Raise 403 when DEMO_MODE is disabled.

    Open registration (create tenant/agent without authentication) is only
    allowed when the server is explicitly started in demo mode.
    Set DEMO_MODE=true in .env to enable. Default is false.
    """
    if not settings.DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Open registration is disabled. "
                "Set DEMO_MODE=true on the server to enable the demo flow."
            ),
        )


# ─── Tenants ────────────────────────────────────────────────────

@router.post(
    "/tenants",
    response_model=TenantOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_tenant(
    payload: TenantCreate,
    db: AsyncSession = Depends(get_db),
):
    _require_demo_mode()
    try:
        tenant = await registry.create_tenant(
            db, name=payload.name, slug=payload.slug
        )
    except registry.RegistryError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return tenant


# ─── Agents ─────────────────────────────────────────────────────

@router.post(
    "/agents",
    response_model=AgentCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent(
    payload: AgentCreate,
    db: AsyncSession = Depends(get_db),
):
    _require_demo_mode()
    try:
        agent, plaintext_key = await registry.create_agent(
            db,
            tenant_id=payload.tenant_id,
            name=payload.name,
            description=payload.description,
            role=payload.role,
            scopes=payload.scopes,
        )
    except registry.RegistryError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return AgentCreateResponse(
        agent=AgentOut.model_validate(agent),
        api_key=plaintext_key,
    )


@router.get("/agents", response_model=list[AgentOut])
async def list_agents(
    db: AsyncSession = Depends(get_db),
    current_agent=Depends(get_current_agent),
):
    """List agents belonging to the caller's tenant only."""
    return await registry.list_agents(db, current_agent.tenant_id)


# ─── Auth ───────────────────────────────────────────────────────

token_limit = rate_limit("token", 10, 60, by_agent=True)
invalid_limit = rate_limit("invalid-token", 10, 60)


@router.post("/agents/token", response_model=AgentTokenResponse)
async def issue_token(
    payload: AgentTokenRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Issue a JWT for an agent. Rate limited: 10 requests/minute per agent."""
    agent = await registry.authenticate_by_api_key(db, api_key=payload.api_key)
    if not agent:
        await invalid_limit(request)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    await token_limit(agent)
    response.headers["Cache-Control"] = "no-store"
    token = create_agent_token(
        key_hash=agent.api_key_hash,
        agent_id=str(agent.id),
        tenant_id=str(agent.tenant_id),
        scopes=agent.scopes,
    )
    return AgentTokenResponse(
        access_token=token,
        signing_key=session_key(token),
        expires_in=settings.AGENTSHIELD_ACCESS_TOKEN_MINUTES * 60,
        scopes=agent.scopes,
    )


@router.get("/agents/me", response_model=AgentOut)
async def me(current_agent=Depends(get_current_agent)):
    return current_agent


@router.post("/agents/{agent_id}/suspend", response_model=AgentOut)
async def suspend(
    agent_id: UUID,
    db: AsyncSession = Depends(get_db),
    current=Depends(get_current_agent),
):
    from app.core.deps import require_admin
    require_admin(current)
    # Verify the target agent belongs to the caller's tenant
    target = await registry.get_agent(db, agent_id)
    if not target or str(target.tenant_id) != str(current.tenant_id):
        raise HTTPException(status_code=404, detail="Agent not found")
    try:
        return await registry.suspend_agent(db, agent_id=agent_id)
    except registry.RegistryError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/agents/security/overview")
async def overview(db: AsyncSession = Depends(get_db), agent=Depends(get_current_agent)):
    """Return only the caller's tenant metadata. Never return signing material."""
    import json
    import os
    import time
    from pathlib import Path

    from app.core.rate_limit import _get_redis

    path = os.getenv("AGENTSHIELD_PROFILES")
    profiles = {}
    if path:
        try:
            profiles = json.loads(Path(path).read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            raise HTTPException(503, "Enrollment file unavailable") from exc
    agents = await registry.list_agents(db, agent.tenant_id)
    data = []
    for member in agents:
        item = profiles.get(f"{agent.tenant_id}/{member.id}")
        if not item:
            continue
        data.append((member, item))
    states = [None] * len(data)
    available = True
    if data:
        try:
            redis = await _get_redis()
            states = await redis.mget([f"shield:activity:{agent.tenant_id}:{m.id}" for m, _ in data])
        except Exception:
            available = False
    rows = []
    now = time.time()
    for (member, item), raw in zip(data, states, strict=True):
        state = json.loads(raw or "{}")
        usage = state.get("usage", {})
        window = state.get("activity", {})
        rows.append({
            "name": member.name, "status": member.status,
            "configured": len(os.getenv(item["secret_env"], "").encode()) >= 32,
            "tools": [name for name, rule in item["tools"].items() if rule["scope"] in member.scopes],
            "units": usage["used"] if usage.get("day") == int(now // 86400) else 0,
            "budget": item["limits"]["daily_units"],
            "points": window["risk"] if window.get("expires", 0) > now else 0,
            "samples": usage.get("samples", 0),
        })
    return {"enforced": bool(path), "available": available, "agents": rows}
