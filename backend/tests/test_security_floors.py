from app.risk_engine.catalog import strongest
from app.risk_engine.deterministic import evaluate


def test_server_metadata():
    result = evaluate(tool="delete_customer", resource_type="public", arguments={})
    assert (result.risk_score, result.resource_type) == (65, "customer")
    assert evaluate(tool="cleanup_record", arguments={}).verdict == "HITL"
    assert evaluate(tool="read_order", resource_type="credential", arguments={}).verdict == "HITL"
    assert strongest("public", "restricted") == strongest("restricted", "public") == "restricted"


async def test_reject_unprivileged_mutations():
    from types import SimpleNamespace

    import pytest
    from app.api.v1 import agents, kill_switch
    from fastapi import HTTPException

    agent = SimpleNamespace(scopes=["approver"])
    for call in (agents.suspend(None, None, agent), kill_switch.activate(None, None, agent),
                 kill_switch.deactivate(None, None, None, agent)):
        with pytest.raises(HTTPException) as error:
            await call
        assert error.value.status_code == 403


def test_numeric_boundaries(monkeypatch):
    monkeypatch.setenv("AGENTSHIELD_AMOUNT_LIMIT", "100000")
    for amount in (1000000, "100000", "1e6", "NaN", -5, True, None):
        assert evaluate(tool="issue_refund", arguments={"amount": amount}).verdict == "BLOCK"
    assert evaluate(tool="refund_order", arguments={"amount": 500}).verdict == "HITL"
    for limit in ("100000", 100000, "1e5", "NaN", False):
        assert evaluate(tool="read_order", arguments={"count": 1, "limit": limit}).verdict == "HITL"


async def test_agent_buckets(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.core import rate_limit

    redis = AsyncMock()
    redis.eval.return_value = 1
    monkeypatch.setattr(rate_limit, "_get_redis", AsyncMock(return_value=redis))
    limit = rate_limit.rate_limit("decide", 120, 60, by_agent=True)
    for agent in ("one", "two", "one"):
        await limit(SimpleNamespace(id=agent, tenant_id="tenant"))
    keys = [call.args[2] for call in redis.eval.call_args_list]
    assert keys[0] == keys[2] != keys[1]
