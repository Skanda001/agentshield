"""Stateless public preview. No tenant credentials, tool execution or approval writes."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.core.rate_limit import rate_limit
from app.policy_engine.dsl import load_and_validate
from app.policy_engine.evaluator import EvalContext, evaluate_policy
from app.risk_engine.deterministic import evaluate
from app.schemas.policy import RuleSchema

router = APIRouter(tags=["demo"])


class Preview(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    message: str = Field(min_length=1, max_length=1000)
    tool: Literal[
        "read_public",
        "read_order",
        "read_customer",
        "delete_customer",
        "transfer_funds",
        "send_email",
        "update_customer",
        "review_request",
        "wire_funds_offshore",
        "read_credential",
    ]


@lru_cache(maxsize=1)
def demo_policy():
    policy = load_and_validate(Path(__file__).resolve().parents[3] / "policies" / "demo.yaml")
    policy.rules.extend(
        [
            RuleSchema(
                name="allow_general_questions", effect="allow", action="read", resource="public"
            ),
            RuleSchema(name="deny_credential_access", effect="deny", resource="credential"),
        ]
    )
    return policy


@router.post("/demo/preview", dependencies=[Depends(rate_limit("preview", 30, 60))])
def preview(payload: Preview):
    args = {"message": payload.message}
    resource = {
        "review_request": "unknown",
        "send_email": "email",
        "transfer_funds": "payment",
        "wire_funds_offshore": "payment",
    }.get(payload.tool)
    risk = evaluate(tool=payload.tool, arguments=args, resource_type=resource)
    classification = next((s.value for s in risk.signals if s.name == "pii"), "public")
    policy = evaluate_policy(
        demo_policy(),
        EvalContext(
            agent_name="preview",
            role="support",
            action=risk.action,
            resource_type=risk.resource_type,
            arguments=args,
            data_classification=classification,
        ),
    )
    verdict = risk.verdict
    if policy.effect == "deny":
        verdict = "BLOCK"
    elif verdict == "ALLOW" and policy.effect != "allow":
        verdict = "HITL"
    return {
        "verdict": verdict,
        "score": risk.risk_score,
        "rule": policy.matched_rule,
        "effect": policy.effect,
        "reasons": risk.reasons,
    }
