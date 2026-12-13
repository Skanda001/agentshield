"""Run from backend with a disposable local lab and Playwright Chromium installed."""

import atexit
import os
import subprocess
import sys

import httpx
from playwright.sync_api import sync_playwright

c = httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", trust_env=False, timeout=20)


def post(route, data, headers=None):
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
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    t = b.new_page(viewport={"width": 1440, "height": 960})
    t.set_default_timeout(16000)
    t.on("pageerror", lambda e: print(str(e)[:150]))
    t.route("https://**", lambda route: route.abort())
    t.goto("http://127.0.0.1:5173/login", wait_until="domcontentloaded")
    t.locator("input[type=password]").fill(workspace["api_key"])
    t.get_by_role("button", name="Sign in", exact=True).click()
    t.locator(".ops-tabs button").nth(1).click()
    t.get_by_text("Open playground", exact=True).click()
    t.get_by_text("● Connector online").wait_for()
    for prompt, label in [
        ("Track order 101", "ALLOW ·"),
        ("Refund ₹500", "ESCALATED ·"),
        ("Pay ₹500 to XYZ account", "BLOCK ·"),
        ("hi", "No tool proposed"),
        ("Refund ₹500 to original card", "ESCALATED ·"),
    ]:
        t.get_by_label("Test prompt").fill(prompt)
        t.get_by_text("Run test", exact=True).click()
        try:
            t.get_by_text(label).first.wait_for()
        except Exception:
            raise
        print(prompt, label)
        if "original" in prompt:
            t.get_by_text("Approve test", exact=True).click()
            t.get_by_text("Approved · Review recorded").wait_for()
            t.reload()
            t.locator(".ops-tabs button").nth(1).click()
            t.get_by_text("Open playground", exact=True).click()
            t.get_by_text("Approved · Review recorded").wait_for()
        elif "Refund" in prompt:
            t.get_by_text("Reject test", exact=True).click()
            t.get_by_text("Rejected · Review recorded").wait_for()
    assert c.get(path, headers=other).status_code == 404
    print("passed")
