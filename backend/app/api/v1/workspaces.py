"""Owner-key onboarding and separate, short-lived local lab identities."""

import os
import re
import secrets
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.preview import MONEY, STATUS
from app.core.config import settings
from app.core.deps import get_current_agent, get_db
from app.core.rate_limit import _get_redis, rate_limit
from app.core.security import create_agent_token, generate_api_key, hash_api_key
from app.db.models.agent import Agent
from app.db.models.tenant import Tenant
from app.gateway.decision_pipeline import run as run_pipeline
from app.gateway.guard import authorize
from app.gateway.tool_adapter import ToolCall
from app.policy_engine.dsl import load_and_validate
from app.schemas.agent import AgentCreateResponse
from app.schemas.decision import DecideRequest
from app.schemas.policy import RuleSchema
from app.services.policy_service import create_policy

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
DB = Annotated[AsyncSession, Depends(get_db)]
Tool = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,59}$")]


class Workspace(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=2, max_length=100)
    owner: str = Field(min_length=2, max_length=100)


class Member(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    role: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,39}$")
    tools: list[Tool] = Field(min_length=1, max_length=32)


def owner(agent):
    if not {"workspace:owner", "admin", "superadmin"}.intersection(agent.scopes):
        raise HTTPException(403, "Workspace owner required")


def identity(tenant, name, role, scopes, description=""):
    key = generate_api_key()
    return Agent(
        id=uuid4(),
        tenant_id=tenant.id,
        name=name,
        role=role,
        description=description,
        scopes=scopes,
        api_key_hash=hash_api_key(key),
    ), key


async def provision(db, tenant, agents):
    document = load_and_validate(Path(__file__).resolve().parents[3] / "policies" / "demo.yaml")
    if tenant.slug.startswith("lab-"):
        document.rules = [r for r in document.rules if r.name != "deny_offshore_wire"]
        document.rules.extend(
            [
                RuleSchema(
                    name="deny_external_payment",
                    effect="deny",
                    action="wire",
                    resource="payment",
                    priority=100,
                ),
                RuleSchema(
                    name="review_original_refund",
                    effect="escalate",
                    action="refund",
                    resource="payment",
                    priority=90,
                ),
            ]
        )
    db.add(tenant)
    await db.flush()
    db.add_all(agents)
    # Policy creation commits the workspace, identities and initial policy together.
    await create_policy(
        db,
        tenant_id=tenant.id,
        name="Starter policy",
        description="Review unknown actions",
        document=document,
    )


@router.post(
    "", response_model=AgentCreateResponse, dependencies=[Depends(rate_limit("signup", 5, 60))]
)
async def register(
    payload: Workspace, db: DB, response: Response, x_workspace_invite: str = Header(default="")
):
    invite = os.getenv("WORKSPACE_INVITE", "")
    if invite or settings.APP_ENV == "production":
        if len(invite) < 32 or not secrets.compare_digest(
            invite.encode(), x_workspace_invite.encode()
        ):
            raise HTTPException(403, "A valid workspace invitation is required")
    tenant = Tenant(id=uuid4(), name=payload.name, slug="ws-" + uuid4().hex)
    principal, key = identity(
        tenant, payload.owner, "owner", ["workspace:owner", "approver", "write:policy"]
    )
    await provision(db, tenant, [principal])
    response.headers["Cache-Control"] = "no-store"
    return {"agent": principal, "api_key": key}


@router.post(
    "/agents",
    response_model=AgentCreateResponse,
    dependencies=[Depends(rate_limit("onboard", 30, 60))],
)
async def add(
    payload: Member, db: DB, response: Response, agent: Agent = Depends(get_current_agent)
):
    owner(agent)
    if payload.role in {"owner", "admin", "superadmin", "approver"}:
        raise HTTPException(422, "Choose a non-administrative agent role")
    tenant = await db.get(Tenant, agent.tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(403, "Workspace inactive")
    item, key = identity(
        tenant,
        payload.name,
        payload.role,
        ["managed", *sorted({"use:" + t for t in payload.tools})],
        payload.description,
    )
    db.add(item)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Agent name already in use") from exc
    response.headers["Cache-Control"] = "no-store"
    return {"agent": item, "api_key": key}


@router.post("/agents/{agent_id}/rotate", response_model=AgentCreateResponse)
async def rotate(
    agent_id: UUID, db: DB, response: Response, agent: Agent = Depends(get_current_agent)
):
    owner(agent)
    item = await db.scalar(
        select(Agent)
        .where(Agent.id == agent_id, Agent.tenant_id == agent.tenant_id)
        .with_for_update()
    )
    if not item or "managed" not in item.scopes or not item.is_active:
        raise HTTPException(404, "Active managed agent not found")
    key = generate_api_key()
    item.api_key_hash = hash_api_key(key)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"agent": item, "api_key": key}


@router.post("/lab", dependencies=[Depends(rate_limit("agent-lab", 10, 60))])
async def lab(db: DB, response: Response):
    if settings.APP_ENV != "development" or os.getenv("LIVE_AGENT_LAB") != "true":
        raise HTTPException(404, "Run the local lab with LIVE_AGENT_LAB=true")
    if os.getenv("AGENTSHIELD_PROFILES"):
        raise HTTPException(409, "Use a separate lab instance without a static signing registry")
    tenant = Tenant(id=uuid4(), name="Order lab", slug="lab-" + uuid4().hex)
    worker, _ = identity(
        tenant,
        "Mira",
        "support",
        [
            "managed",
            "lab:worker",
            "use:read_order",
            "use:refund_order",
            "use:wire_external_payment",
        ],
    )
    reviewer, _ = identity(tenant, "Review desk", "reviewer", ["lab:reviewer", "approver"])
    await provision(db, tenant, [worker, reviewer])

    def token(item):
        return create_agent_token(
            agent_id=str(item.id),
            tenant_id=str(tenant.id),
            scopes=item.scopes,
            key_hash=item.api_key_hash,
            expires_minutes=15,
        )

    response.headers["Cache-Control"] = "no-store"
    return {"worker": token(worker), "reviewer": token(reviewer), "agent_id": worker.id}


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    message: str = Field(min_length=1, max_length=300)
    approval_id: UUID | None = None


@router.post("/lab/run", dependencies=[Depends(rate_limit("live-order-lab", 60, 60))])
async def run_support_agent(
    payload: Message, request: Request, db: DB, agent: Agent = Depends(get_current_agent)
):
    """A bounded order agent. Only the gateway can release the sandbox tools."""
    if (
        settings.APP_ENV != "development"
        or os.getenv("LIVE_AGENT_LAB") != "true"
        or "lab:worker" not in agent.scopes
    ):
        raise HTTPException(403, "Start a local lab session first")
    msg = " ".join(payload.message.lower().split())
    args = {"message": payload.message, "order_id": "101"}
    if re.fullmatch(
        r"(?:please )?(?:(?:issue|process) (?:a )?)?refund (?:₹|rs[.]? |inr )?500(?: for order #?101)?(?: to (?:the )?original payment method)?[.!]?",
        msg,
    ):
        tool = "refund_order"
        args.update(amount=500, refund_method="original")
    elif MONEY.search(msg) and not STATUS.fullmatch(msg):
        tool = "wire_external_payment"
    elif re.fullmatch(
        r"(?:please )?(?:(?:where is|track|show|check|read|look up|status of) )?(?:my )?(?:order|refund status for order) #?101(?: status)?[?.!]?",
        msg,
    ):
        tool = "read_order"
    else:
        raise HTTPException(
            422, "Try 'Track order 101' or 'Refund ₹500'. This agent only handles sample order 101."
        )
    call = DecideRequest(
        tool=tool,
        arguments=args,
        resource_type="order" if tool == "read_order" else "payment",
        approval_id=payload.approval_id,
    )
    context = await authorize(request, agent, call)
    result = await run_pipeline(
        db,
        agent=agent,
        context=context,
        call=ToolCall(
            tool=call.tool,
            arguments=call.arguments,
            resource_type=call.resource_type,
            approval_id=call.approval_id,
        ),
    )
    decision = result.response
    output = None
    if decision.verdict == "ALLOW" and not decision.masked:
        redis = await _get_redis()
        if redis is None:
            raise HTTPException(503, "Sandbox ledger unavailable")
        key = f"lab:refund:{agent.id}:101"
        try:
            if tool == "read_order":
                refunded = await redis.exists(key)
                output = "Order 101 · Wireless keyboard · " + (
                    "₹500 refunded to original card"
                    if refunded
                    else "Delivered · ₹500 paid · Eligible for refund"
                )
            elif tool == "refund_order" and payload.approval_id:
                created = await redis.set(key, str(decision.decision_id), nx=True, ex=3600)
                output = (
                    "Sandbox refund recorded · ₹500 returned to original card"
                    if created
                    else "Already refunded · No duplicate credit"
                )
        except RedisError as exc:
            raise HTTPException(
                503, "Sandbox ledger unavailable. Check the order before retrying."
            ) from exc
    return {"decision": decision, "output": output}
