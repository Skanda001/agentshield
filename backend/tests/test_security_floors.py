from app.risk_engine.catalog import strongest
from app.risk_engine.deterministic import evaluate


def test_server_metadata():
    result = evaluate(tool="delete_customer", resource_type="public", arguments={})
    assert (result.risk_score, result.resource_type) == (65, "customer")
    assert evaluate(tool="cleanup_record", arguments={}).verdict == "HITL"
    assert evaluate(tool="read_order", resource_type="credential", arguments={}).verdict == "HITL"
    assert strongest("public", "restricted") == strongest("restricted", "public") == "restricted"
