from contextlib import contextmanager
from uuid import uuid4

from app.core import rate_limit
from app.core.config import settings
from app.main import app
from fastapi.testclient import TestClient


@contextmanager
def client():
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        try:
            yield c
        finally:
            if rate_limit._pool is not None:
                c.portal.call(rate_limit._pool.aclose)
                rate_limit._pool = None


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_live_lab(monkeypatch):
    monkeypatch.setenv("LIVE_AGENT_LAB", "true")
    monkeypatch.delenv("AGENTSHIELD_PROFILES", raising=False)
    with client() as c:
        monkeypatch.setattr(settings, "APP_ENV", "production")
        assert c.post("workspaces/lab").status_code == 404
        monkeypatch.setattr(settings, "APP_ENV", "development")
        session = c.post("workspaces/lab").json()
        worker, reviewer = auth(session["worker"]), auth(session["reviewer"])

        def run(text, approval=None):
            response = c.post(
                "workspaces/lab/run",
                headers=worker,
                json={"message": text, "approval_id": approval},
            )
            assert response.status_code == 200, response.text
            return response.json()

        assert "Delivered" in run("Track order 101")["output"]
        blocked = run("Pay ₹500 to XYZ account")
        assert blocked["decision"]["verdict"] == "BLOCK" and blocked["output"] is None
        msg = "Refund ₹500 to the original payment method"
        result = run(msg)
        assert result["decision"]["verdict"] == "HITL" and result["output"] is None
        key = result["decision"]["approval_id"]
        path = f"approvals/{key}/decide"
        assert c.post(path, headers=worker, json={"approved": True}).status_code == 403
        assert c.post(path, headers=reviewer, json={"approved": True}).status_code == 200
        assert "recorded" in run(msg, key)["output"]
        assert run(msg, key)["decision"]["verdict"] == "BLOCK"
        assert "refunded" in run("Track order 101")["output"]
        again = run(msg)["decision"]["approval_id"]
        assert (
            c.post(
                f"approvals/{again}/decide", headers=reviewer, json={"approved": True}
            ).status_code
            == 200
        )
        assert "No duplicate credit" in run(msg, again)["output"]


def test_workspace(monkeypatch):
    monkeypatch.delenv("WORKSPACE_INVITE", raising=False)
    monkeypatch.delenv("AGENTSHIELD_PROFILES", raising=False)
    with client() as c:

        def login(key):
            return auth(c.post("agents/token", json={"api_key": key}).json()["access_token"])

        def create():
            return c.post("workspaces", json={"name": "Example", "owner": "Sam"})

        monkeypatch.setattr(settings, "APP_ENV", "production")
        assert create().status_code == 403
        monkeypatch.setattr(settings, "APP_ENV", "development")
        owner = login(create().json()["api_key"])
        payload = {"name": "Bot" + uuid4().hex[:6], "role": "support", "tools": ["read_order"]}
        member = c.post("workspaces/agents", headers=owner, json=payload).json()
        from tests.signing import sign
        session = c.post("agents/token", json={"api_key": member["api_key"]}).json()
        bot = auth(session["access_token"])
        assert c.post("workspaces/agents", headers=bot, json=payload).status_code == 403
        request = c.build_request("POST", "decide", headers=bot, json={"tool": "read_order"})
        assert c.send(request).status_code == 403
        sign(request, session["signing_key"])
        assert c.send(request).json()["verdict"] == "ALLOW"
        assert c.send(request).status_code == 403
        denied = c.build_request("POST", "decide", headers=bot, json={"tool": "transfer_funds"})
        sign(denied, session["signing_key"])
        assert c.send(denied).status_code == 403
        path = "workspaces/agents/" + member["agent"]["id"] + "/rotate"
        assert c.post(path, headers=login(create().json()["api_key"])).status_code == 404
        assert c.post(path, headers=owner).status_code == 200
        assert c.get("agents/me", headers=bot).status_code == 401


def test_public_reviewer(monkeypatch):
    monkeypatch.delenv("AGENTSHIELD_PROFILES", raising=False)
    with client() as c:
        monkeypatch.setattr(settings, "APP_ENV", "production")
        demo = c.post("workspaces/reviewer-demo").json()
        other = c.post("workspaces/reviewer-demo").json()
        reviewer = auth(demo["reviewer"])
        worker = auth(demo["worker"])
        assert c.get("agents", headers=reviewer).status_code == 403
        assert c.get("decisions", headers=worker).status_code == 403
        call = c.post("workspaces/lab/run", headers=worker, json={"message": "Refund ₹500"})
        key = call.json()["decision"]["approval_id"]
        assert c.get("decisions/stats", headers=reviewer).json()["escalate"] == 1
        assert c.get("approvals", headers=auth(other["reviewer"])).json() == []
        assert (
            c.post(
                f"approvals/{key}/decide", headers=auth(other["reviewer"]), json={"approved": True}
            ).status_code
            == 404
        )
        assert (
            c.post(
                f"approvals/{key}/decide", headers=reviewer, json={"approved": False}
            ).status_code
            == 200
        )
        invite = uuid4().hex
        monkeypatch.setenv("WORKSPACE_INVITE", invite)
        assert (
            c.post(
                "workspaces",
                headers={"X-Workspace-Invite": invite},
                json={"name": "Test workspace", "owner": "Reviewer"},
            ).status_code
            == 200
        )


def test_production_limits_and_readiness(monkeypatch):
    with client() as c:
        monkeypatch.setattr(settings, "APP_ENV", "production")
        monkeypatch.delenv("AGENTSHIELD_PROFILES", raising=False)
        monkeypatch.setenv("WORKSPACE_INVITE", uuid4().hex)
        assert c.get("ready").json()["status"] == "ready"
        payload = {"name": "Trial", "owner": "Tester"}
        for _ in range(6):
            response = c.post("workspaces", json=payload)
        assert response.status_code == 429
        assert response.headers["retry-after"]
        monkeypatch.setenv("AGENTSHIELD_SHADOW_MODEL", "/missing-model")
        assert c.get("ready").status_code == 503
