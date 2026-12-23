"""Shared FastAPI dependencies."""
from collections.abc import AsyncGenerator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_agent_token, matches_agent
from app.db.models.agent import Agent
from app.db.session import AsyncSessionLocal

# Declares a security scheme so Swagger UI shows the "Authorize" button.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def get_current_agent(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Agent:
    """Resolve the calling agent from the Authorization: Bearer <JWT> header."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_agent_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    agent_id = payload.get("sub")
    if not agent_id:
        raise HTTPException(status_code=401, detail="Token missing subject")

    result = await db.execute(select(Agent).where(Agent.id == agent_id))
    agent = result.scalar_one_or_none()

    if not agent or not matches_agent(payload, agent):
        raise HTTPException(status_code=401, detail="Agent not found")
    if agent.status != "active" or not agent.is_active:
        raise HTTPException(status_code=403, detail="Agent is not active")

    route = request.scope["route"].path
    if "lab:worker" in agent.scopes:
        if route != "/api/v1/workspaces/lab/run":
            raise HTTPException(403, "Lab agent is restricted to sandbox tools")
        return agent
    if "managed" in agent.scopes and route not in {
        "/api/v1/decide", "/api/v1/agents/me",
        "/api/v1/workspaces/connector/poll",
        "/api/v1/workspaces/connector/{job_id}/proposal",
    }:
        raise HTTPException(403, "Tool credentials cannot manage a workspace")
    if "lab:reviewer" in agent.scopes and route not in {
        "/api/v1/approvals/{approval_id}/decide",
        "/api/v1/approvals",
        "/api/v1/decisions",
        "/api/v1/decisions/stats",
    }:
        raise HTTPException(403, "Lab reviewer can only review approvals")
    return agent


async def get_optional_agent(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Agent | None:
    """Resolve calling agent when a valid Bearer token is provided."""
    if not credentials or credentials.scheme.lower() != "bearer":
        return None

    payload = decode_agent_token(credentials.credentials)

    if not payload or not payload.get("sub"):
        return None

    result = await db.execute(
        select(Agent).where(Agent.id == payload["sub"])
    )
    agent = result.scalar_one_or_none()

    if not agent or not matches_agent(payload, agent):
        return None

    if {"lab:worker", "lab:reviewer"}.intersection(agent.scopes):
        raise HTTPException(403, "Demo identities cannot use plugins")
    if agent.status != "active" or not agent.is_active:
        return None

    return agent


def require_admin(agent):
    if not {"admin", "superadmin"}.intersection(agent.scopes or ()):
        raise HTTPException(403, "Admin scope required")
