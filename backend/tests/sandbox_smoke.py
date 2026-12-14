"""Run from backend against a disposable local lab."""

import atexit
import os
import subprocess
import sys
import time

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", trust_env=False, timeout=20)


def post(route, data, headers=None):
    if route == "workspaces" and os.getenv("TEST_WORKSPACE_INVITE"):
        headers = {"X-Workspace-Invite": os.environ["TEST_WORKSPACE_INVITE"]}
    r = c.post(route, json=data, headers=headers)
    assert r.status_code == 200, (route, r.status_code)
    return r.json()


def session(record):
    return {
        "Authorization": "Bearer "
        + post("agents/token", {"api_key": record["api_key"]})["access_token"]
    }


workspace = post("workspaces", {"name": "Demo", "owner": "Owner"})
owner = session(workspace)
a = post(
    "workspaces/agents",
    {
        "name": "Support",
        "role": "support",
        "tools": ["read_order", "refund_order", "wire_funds_offshore"],
    },
    owner,
)
other = session(post("workspaces", {"name": "Second", "owner": "Owner"}))
path = "workspaces/agents/" + a["agent"]["id"] + "/play"
assert c.get(path, headers=other).status_code == 404
assert c.post(path, json={"message": "hi"}, headers=owner).status_code == 409
worker = subprocess.Popen(
    [sys.executable, "../frontend/public/connect_agent.py", "http://127.0.0.1:8000"],
    env={**os.environ, "AGENTSHIELD_API_KEY": a["api_key"], "NO_PROXY": "127.0.0.1"},
)
atexit.register(worker.terminate)


def until(fn):
    for i in range(45):
        state = c.get(path, headers=owner).json()
        if fn(state):
            return state["run"]
        time.sleep(0.5)
    raise AssertionError(state)


until(lambda s: s["online"])


def run(message, sandbox=True):
    job = post(path, {"message": message, "sandbox": sandbox}, owner)
    result = until(
        lambda s: s["run"]["id"] == job["id"] and s["run"]["stage"] != "Waiting for agent"
    )
    print(message, result.get("output"), result["decision"]["verdict"], flush=True)
    return result


def refund(ok):
    job = run("Refund ₹500")
    assert not job["output"]
    post("approvals/" + job["decision"]["approval_id"] + "/decide", {"approved": ok}, owner)
    if ok:
        return until(lambda s: s["run"].get("output"))["output"]


assert not run("Track order 101", False)["output"]
assert "paid" in run("Track order 101")["output"]
assert not run("Pay ₹500 to XYZ account")["output"]
refund(False)
assert "paid" in run("Track order 101")["output"]
assert "refunded" in refund(True)
assert "refunded" in run("Track order 101")["output"]
assert "duplicate" in refund(True)
print("SANDBOX PASSED")
