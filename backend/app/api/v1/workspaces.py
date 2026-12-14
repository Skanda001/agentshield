"""Owner-key onboarding and separate, short-lived local lab identities."""

import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.preview import MONEY, STATUS
from app.core.config import settings
from app.core.deps import get_current_agent, get_db
from app.core.rate_limit import _get_redis, rate_limit
from app.core.security import create_agent_token, generate_api_key, hash_api_key
from app.db.models.agent import Agent
from app.db.models.approval import Approval
from app.db.models.tenant import Tenant
from app.gateway.decision_pipeline import run as run_pipeline
from app.gateway.guard import authorize
from app.gateway.playground import eligible, execute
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
    return await open_demo(db, response)


@router.post("/reviewer-demo", dependencies=[Depends(rate_limit("reviewer-demo", 5, 60))])
async def open_demo(db: DB, response: Response):
    """Issue only short-lived sandbox capabilities, never an owner credential."""
    if os.getenv("AGENTSHIELD_PROFILES") or os.getenv("DISABLE_REVIEWER_DEMO") == "true":
        raise HTTPException(503, "Reviewer demo temporarily unavailable")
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
    if "lab:worker" not in agent.scopes or os.getenv("DISABLE_REVIEWER_DEMO") == "true":
        raise HTTPException(403, "Start a demo session first")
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
    # Each demo agent owns exactly one fictional order. Its first consumed
    # refund approval is the receipt. Serialize concurrent refund attempts
    # until the gateway commits the decision and consumes its approval.
    receipt = (
        select(Approval.id)
        .where(
            Approval.tenant_id == agent.tenant_id,
            Approval.agent_id == agent.id,
            Approval.tool == "refund_order",
            Approval.status == "used",
        )
        .limit(1)
    )
    already_paid = False
    if tool == "refund_order" and payload.approval_id:
        await db.scalar(select(Agent.id).where(Agent.id == agent.id).with_for_update())
        already_paid = await db.scalar(receipt) is not None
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
        if tool == "read_order":
            output = "Order 101 · Wireless keyboard · " + (
                "₹500 refunded to original card"
                if await db.scalar(receipt) is not None
                else "Delivered · ₹500 paid · Eligible for refund"
            )
        elif tool == "refund_order" and payload.approval_id:
            output = (
                "Already refunded · No duplicate credit"
                if already_paid
                else "Sandbox refund recorded · ₹500 returned to original card"
            )
    return {"decision": decision, "output": output}


# One short-lived, single-consumer test per credential. Rotating the key
# automatically disconnects the old mailbox and invalidates queued requests.


class Prompt(BaseModel):
    sandbox: bool = False
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    message: str = Field(min_length=1, max_length=1000)


class Proposal(BaseModel):
    reply: str | None = Field(None, max_length=1200)
    model_config = ConfigDict(extra="forbid")
    tool: Tool | None = None
    arguments: dict = Field(default_factory=dict)
    resource_type: str | None = Field(None, max_length=80)


async def mailbox(agent):
    if (
        "managed" not in agent.scopes
        or not agent.is_active
        or agent.status != "active"
        or "lab:worker" in agent.scopes
    ):
        raise HTTPException(403, "Managed workspace agent required")
    redis = await _get_redis()
    if redis is None:
        raise HTTPException(503, "Playground unavailable")
    version = hashlib.sha256(agent.api_key_hash.encode()).hexdigest()
    return redis, f"play:{agent.tenant_id}:{agent.id}:{version}"


async def selected(db, agent, agent_id):
    owner(agent)
    target = await db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.tenant_id == agent.tenant_id)
    )
    if not target:
        raise HTTPException(404, "Agent unavailable")
    return await mailbox(target)


@router.get("/agents/{agent_id}/play")
async def play_status(
    agent_id: UUID, db: DB, response: Response, agent: Agent = Depends(get_current_agent)
):
    redis, key = await selected(db, agent, agent_id)
    response.headers["Cache-Control"] = "no-store"
    raw = await redis.get(key)
    state = json.loads(raw) if raw else None
    approval = (state or {}).get("decision", {}).get("approval_id")
    if approval:
        state["review"] = await db.scalar(
            select(Approval.status).where(
                Approval.id == UUID(approval),
                Approval.agent_id == agent_id,
                Approval.tenant_id == agent.tenant_id,
            )
        )
    return {
        "online": bool(await redis.exists(key + ":online")),
        "run": state,
    }


@router.post("/agents/{agent_id}/play", dependencies=[Depends(rate_limit("play", 20, 60))])
async def play(agent_id: UUID, payload: Prompt, db: DB, agent: Agent = Depends(get_current_agent)):
    redis, key = await selected(db, agent, agent_id)
    if not await redis.exists(key + ":online"):
        raise HTTPException(409, "Start the connector first")
    previous = json.loads(await redis.get(key) or "{}")
    if previous.get("awaiting_review"):
        status = await db.scalar(
            select(Approval.status).where(
                Approval.id == UUID(previous["decision"]["approval_id"]),
                Approval.agent_id == agent_id,
                Approval.tenant_id == agent.tenant_id,
            )
        )
        if status in {"pending", "approved", "used"}:
            raise HTTPException(409, "Finish the sandbox review before starting another test")
    job = {
        "id": str(uuid4()),
        "sandbox": payload.sandbox,
        "message": payload.message,
        "stage": "Waiting for agent",
    }
    if not await redis.set(key + ":busy", job["id"], nx=True, ex=60):
        raise HTTPException(409, "A test is already running. Try again shortly.")
    await redis.set(key, json.dumps(job), ex=60)
    return job


@router.post("/connector/poll")
async def poll(request: Request, db: DB, agent: Agent = Depends(get_current_agent)):
    redis, key = await mailbox(agent)
    await redis.set(key + ":online", "1", ex=12)
    raw = await redis.get(key)
    job = json.loads(raw) if raw else None
    if job and job.get("awaiting_review"):
        await resume_sandbox(request, db, agent, redis, key, raw, job)
        return None
    if job and job["stage"] == "Waiting for agent":
        if await redis.set(key + ":claim:" + job["id"], "1", nx=True, ex=65):
            return job
    return None


@router.post("/connector/{job_id}/proposal")
async def propose(
    job_id: UUID,
    payload: Proposal,
    request: Request,
    db: DB,
    agent: Agent = Depends(get_current_agent),
):
    redis, key = await mailbox(agent)
    raw = await redis.get(key)
    if (
        not raw
        or json.loads(raw)["id"] != str(job_id)
        or not await redis.exists(key + ":claim:" + str(job_id))
    ):
        raise HTTPException(409, "Test expired")
    if len(json.dumps(payload.arguments)) > 8192:
        raise HTTPException(422, "Arguments too large")
    if not await redis.set(key + ":used:" + str(job_id), "1", nx=True, ex=360):
        raise HTTPException(409, "Proposal already submitted")
    job = json.loads(raw)
    job["reply"] = payload.reply
    job["stage"] = "No tool proposed"
    if payload.tool:
        args = {**payload.arguments, "_playground_id": str(job_id), "_prompt": job["message"]}
        call = DecideRequest(tool=payload.tool, arguments=args, resource_type=payload.resource_type)
        try:
            context = await authorize(request, agent, call)
            result = await run_pipeline(
                db,
                agent=agent,
                context=context,
                call=ToolCall(tool=call.tool, arguments=args, resource_type=call.resource_type),
            )
            decision = result.response
            job.update(
                stage="Evaluated",
                decision=decision.model_dump(mode="json", exclude={"masked_arguments"}),
                arguments=decision.masked_arguments if decision.masked else payload.arguments,
            )
            job["resource"] = payload.resource_type
            job["awaiting_review"] = bool(
                decision.verdict == "HITL" and decision.approval_id and eligible(job)
            )
            job["output"] = await execute(redis, key, job, decision)
        except HTTPException as exc:
            if exc.status_code not in (403, 422):
                raise
            job.update(
                stage="Gateway rejected the proposal", tool=payload.tool, reason=str(exc.detail)
            )
    # Never overwrite a subsequent run, even if evaluation finishes late.
    await redis.eval(
        """
        if redis.call('get',KEYS[1]) == ARGV[1] then
          redis.call('set',KEYS[2],ARGV[2],'EX',300)
          redis.call('del',KEYS[1])
        end
        return 1
    """,
        2,
        key + ":busy",
        key,
        str(job_id),
        json.dumps(job),
    )
    return {"received": True}


async def resume_sandbox(request, db, agent, redis, key, raw, job):
    """Only the original connector can redeem the dashboard's approval."""
    original = job["decision"]
    approval_id = UUID(original["approval_id"])
    status = await db.scalar(
        select(Approval.status).where(
            Approval.id == approval_id,
            Approval.agent_id == agent.id,
            Approval.tenant_id == agent.tenant_id,
        )
    )
    if status != "approved":
        return
    if not await redis.set(key + ":resume:" + job["id"], "1", nx=True, ex=360):
        return
    args = {**job["arguments"], "_playground_id": job["id"], "_prompt": job["message"]}
    call = DecideRequest(
        tool=original["tool"],
        arguments=args,
        resource_type=job["resource"],
        approval_id=approval_id,
    )
    job["awaiting_review"] = False
    try:
        context = await authorize(request, agent, call)
        result = await run_pipeline(
            db,
            agent=agent,
            context=context,
            call=ToolCall(
                tool=call.tool,
                arguments=args,
                resource_type=call.resource_type,
                approval_id=approval_id,
            ),
        )
        job["resume_verdict"] = result.response.verdict
        job["output"] = await execute(redis, key, job, result.response, resumed=True)
    except HTTPException:
        job["resume_verdict"] = "Gateway refused execution"
    await redis.eval(
        """
        if redis.call('get',KEYS[1]) == ARGV[1] then
            redis.call('set',KEYS[1],ARGV[2],'KEEPTTL')
        end
        return 1
    """,
        1,
        key,
        raw,
        json.dumps(job),
    )
