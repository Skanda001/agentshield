"""Signed local demonstration. Use a disposable migrated database and private Redis."""
import argparse
import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.services import policy_service
from app.policy_engine.dsl import load_and_validate
from app.schemas.policy import RuleSchema
from app.services.agent_registry import create_agent, create_tenant
from shield.client import ShieldClient
from shield.decorator import protect
from shield.exceptions import ShieldBlocked, ShieldEscalated

URL = "http://127.0.0.1:8000"
TOOLS = {
    "Support": [("read_order", "order", "order_id", "sensitive_read"),
                ("send_report", "report", "channel", "outbound")],
    "Finance": [("read_invoice", "invoice", "invoice_id", "other"),
                ("read_balance", "payment", "account", "other"),
                ("transfer_funds", "payment", "amount", "other"),
                ("wire_funds_offshore", "payment", "amount", "other")],
}


async def provision(folder):
    profiles, clients = {}, {}
    async with AsyncSessionLocal() as db:
        tenant = await create_tenant(db, name="Review lab", slug="lab-" + uuid4().hex[:10])
        document = load_and_validate(Path("policies/demo.yaml"))
        document.rules.append(RuleSchema(name="invoice_lookup", action="read", resource="invoice", effect="allow"))
        await policy_service.create_policy(db, tenant_id=tenant.id, name="Review policy",
                                           description="Local lab", document=document)
        for name, tools in TOOLS.items():
            rules = {}
            for tool, resource, field, kind in tools:
                rules[tool] = dict(scope="use:" + tool, resource=resource,
                                   classification="internal", required=[field],
                                   allowed=[field], kind=kind, points=1, units=2)
            agent, key = await create_agent(
                db, tenant_id=tenant.id, name=name, description="Local fixture",
                role="support", scopes=[r["scope"] for r in rules.values()])
            env = "LAB_SIGN_" + name.upper()
            secret = secrets.token_hex(32)
            clients[name] = key, secret
            os.environ[env] = secret
            profiles[f"{tenant.id}/{agent.id}"] = dict(
                secret_env=env, tools=rules,
                limits=dict(daily_units=100, calls_per_minute=30, consecutive=8))
        _, key = await create_agent(db, tenant_id=tenant.id, name="Supervisor",
                                    description="Local operator", role="admin", scopes=["admin"])
        (folder / "operator.key").write_text(key)
    path = folder / "profiles.json"
    path.write_text(json.dumps(profiles))
    os.environ["AGENTSHIELD_PROFILES"] = str(path)
    return clients


def exercise(clients):
    results = []
    for name, (key, secret) in clients.items():
        os.environ["AGENTSHIELD_SIGNING_SECRET"] = secret
        client = ShieldClient(api_url=URL, api_key=key)
        token = client._headers()
        body = {"tool": TOOLS[name][0][0], "arguments": {TOOLS[name][0][2]: "101"}}
        response = httpx.post(URL + "/api/v1/decide", headers=token, json=body)
        if response.status_code != 403 or "timestamp" not in response.text:
            raise RuntimeError("Unsigned control did not receive the expected rejection")
        results.append(dict(agent=name, tool=body["tool"], result="REJECT", reason="Unsigned control · HTTP 403",
                            ms=round(response.elapsed.total_seconds()*1000, 2)))
        fixtures = {"read_invoice": ("101", "Invoice 101 · Paid"), "read_order": ("101", "Dispatched"), "send_report": ("internal", "Draft ready"),
                    "read_balance": ("101", "Balance 4500"), "transfer_funds": (100, "Transfer simulated"),
                    "wire_funds_offshore": (200, "Wire simulated")}
        for tool, _, field, _ in TOOLS[name]:
            value, description = fixtures[tool]
            def lookup(**kwargs):
                if kwargs.get(field) != value:
                    raise ValueError("Unknown fixture")
                return description

            wrapped = protect(client=client, tool=tool)(lookup)
            start = time.perf_counter()
            try:
                reason = wrapped(**{field: value})
                outcome = "ALLOW"
            except ShieldEscalated as exc:
                reason, outcome = exc.reason, "HITL"
            except ShieldBlocked as exc:
                if not exc.decision_id:
                    raise
                reason, outcome = exc.reason, "BLOCK"
            results.append(dict(agent=name, tool=tool, result=outcome, reason=reason,
                                ms=round((time.perf_counter()-start)*1000, 2)))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stay", action="store_true")
    args = parser.parse_args()
    if settings.APP_ENV != "development" or not all(
        httpx.URL(url).host in {"localhost", "127.0.0.1"}
        for url in [settings.DATABASE_URL, settings.REDIS_URL]
    ):
        raise SystemExit("Requires local development services")
    for variable in ("ALL_PROXY", "all_proxy"):
        os.environ.pop(variable, None)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    folder = args.folder.resolve()
    folder.mkdir(mode=0o700)
    clients = asyncio.run(provision(folder))
    with subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host",
                           "127.0.0.1", "--port", "8000"], env={**os.environ, "DEMO_MODE": "false", "SLACK_WEBHOOK_URL": ""}) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("Gateway failed to start")
                try:
                    if httpx.get(URL + "/api/v1/health").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError("Gateway timeout")
            results = exercise(clients)
            (folder / "trace.json").write_text(json.dumps(results, indent=2))
            print("Review trace and operator key in", folder, flush=True)
            if args.stay:
                proc.wait()
        finally:
            proc.terminate()
