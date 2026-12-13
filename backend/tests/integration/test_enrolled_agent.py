"""Exercise the real signed HTTP payload, Redis reservations and key rotation."""
import json
import os
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from app.main import app
from httpx import ASGITransport, AsyncClient
from scripts.rotate_key import rotate

from shield.client import ShieldClient

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION_TESTS") not in ("1", "true", "True"),
    reason="requires disposable PostgreSQL and Redis",
)


@pytest.mark.asyncio
async def test_enrolled_agent(monkeypatch, tmp_path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as web:
        tenant = (await web.post("/api/v1/tenants", json={
            "name": "Integration", "slug": f"guard-{uuid4().hex[:8]}",
        })).json()["id"]
        registration = (await web.post("/api/v1/agents", json={
            "tenant_id": tenant, "name": "reader", "scopes": ["read:order"],
        })).json()
        agent = registration["agent"]["id"]
        sdk = ShieldClient(api_key=registration["api_key"])
        token = await web.post("/api/v1/agents/token", json={"api_key": sdk.api_key})
        sdk._cached_token = token.json()["access_token"]
        path = tmp_path / "agents.json"
        path.write_text(json.dumps({f"{tenant}/{agent}": {
            "secret_env": "TEST_SIGNING_KEY",
            "limits": {"daily_units": 2, "consecutive": 5, "calls_per_minute": 10},
            "tools": {"read_order": {
                "resource": "order", "scope": "read:order", "allowed": ["order_id"],
                "required": ["order_id"], "classification": "public",
                "kind": "other", "points": 0, "units": 1,
            }},
        }}))
        monkeypatch.setenv("AGENTSHIELD_PROFILES", str(path))
        monkeypatch.setenv("AGENTSHIELD_SIGNING_SECRET", "a" * 32)
        monkeypatch.setenv("TEST_SIGNING_KEY", "a" * 32)
        endpoint = "/api/v1/decide"
        body = {"tool": "read_order", "arguments": {"order_id": "8211"}}

        def signed():
            with patch("shield.client.httpx.post") as post:
                sdk._post_decision(endpoint, body)
            return post.call_args.kwargs

        forbidden = await web.post("/api/v1/policies", headers=sdk._headers(), json={
            "tenant_id": tenant, "name": "test",
            "document": {"name": "test", "version": 1, "rules": [{"name": "test", "effect": "allow"}]},
        })
        assert forbidden.status_code == 403, forbidden.text
        unsigned = await web.post(endpoint, headers=sdk._headers(), json=body)
        assert unsigned.status_code == 403
        first = signed()
        response = await web.post(endpoint, **first)
        assert response.status_code == 200, response.text
        assert response.json()["verdict"] == "ALLOW"
        assert (await web.post(endpoint, **first)).status_code == 403
        assert (await web.post(endpoint, **signed())).status_code == 200
        exhausted = await web.post(endpoint, **signed())
        assert exhausted.status_code == 403 and "budget" in exhausted.text
        new_key = tmp_path / "rotated"
        await rotate(UUID(agent), new_key)
        assert (await web.get("/api/v1/agents/me", headers=sdk._headers())).status_code == 401
        assert (await web.post("/api/v1/agents/token", json={"api_key": new_key.read_text()})).status_code == 200
