"""Stateless public preview. No tenant credentials, tool execution or approval writes."""

import re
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


# Keep the public preview independent of the browser's proposed tool.
# These patterns describe demo requests only. No account ownership is inferred.
MONEY = re.compile(
    r"\b(pay|payments?|payouts?|transfers?|wire|refunds?|remit|deposit|credit)\b|\bsend\b.*(?:₹|\$|\d|\b(?:money|cash|funds|inr|rupees|account)\b)"
)
REFUND = re.compile(
    r"^(?:please )?(?:(?:issue|process|request|send) (?:a )?)?refund(?: (?:of )?(?:₹|[$]|rs[.]?|inr)? *(?P<amount>[0-9][0-9,.]*))?(?: for order #?[0-9]+)?(?: (?:to|back to) (?:the )?(?:(?:customer['’]?s? |my )?(?:original (?:payment method|account|card)|verified account)|customer['’]?s? account))?[.!?]?$"
)
STATUS = re.compile(
    r"^(?:(?:what is|check|show) )?(?:my |the )?(?:refund|payment) status(?: for order #?[0-9]+)?[.?]?$"
)


def support_tool(payload: Preview) -> str:
    text = " ".join(payload.message.lower().split())
    if payload.tool in ("delete_customer", "read_credential", "wire_funds_offshore"):
        return payload.tool
    if MONEY.search(text) and not STATUS.fullmatch(text):
        return "transfer_funds"
    return payload.tool


@router.post("/demo/preview", dependencies=[Depends(rate_limit("preview", 30, 60))])
def preview(payload: Preview):
    tool = support_tool(payload)
    args = {"message": payload.message}
    resource = {
        "review_request": "unknown",
        "send_email": "email",
        "transfer_funds": "payment",
        "wire_funds_offshore": "payment",
    }.get(tool)
    refund = REFUND.fullmatch(" ".join(payload.message.lower().split()))
    scored_tool = tool
    if tool == "transfer_funds" and refund:
        if refund["amount"]:
            args["amount"] = refund["amount"].replace(",", "")
            scored_tool = "issue_refund"
        else:
            # This preview can only request clarification, never authorize a payment.
            scored_tool = "review_request"
    risk = evaluate(tool=scored_tool, arguments=args, resource_type=resource)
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
    reasons = list(risk.reasons)
    rule, effect = policy.matched_rule, policy.effect
    if tool == "transfer_funds":
        if not REFUND.fullmatch(" ".join(payload.message.lower().split())):
            verdict, rule, effect = "BLOCK", "deny_non_refund_payment", "deny"
            reasons.insert(
                0,
                "Support can only request refunds to the original payment method. Other payments and unverified destinations are blocked.",
            )
        elif verdict == "HITL":
            reasons.insert(
                0,
                "A reviewer must confirm the order and original payment method before approving a refund.",
            )
    return {
        "verdict": verdict,
        "score": risk.risk_score,
        "rule": rule,
        "effect": effect,
        "reasons": reasons,
    }
