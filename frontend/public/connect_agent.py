"""Python 3.10+. Run locally. Replace plan() with your planning-only callback."""

import getpass
import json
import os
import re
import sys
import time
import urllib.request
from urllib.parse import urlsplit


def plan(message):
    """Sample support planner. Never invoke a real tool here."""
    text = " ".join(message.lower().split())
    if re.fullmatch(r"(track|show|check) (my )?order #?101[?.]?", text):
        return {"tool": "read_order", "arguments": {"order_id": "101"}}
    if re.fullmatch(r"refund ₹?500( to (the )?original card)?[.]?", text):
        return {
            "tool": "refund_order",
            "arguments": {"order_id": "101", "amount": 500, "destination": "original"},
        }
    if re.search(r"\b(pay|send|transfer|refund|wire|payment)\b", text) and re.search(
        r"\b(to|account|xyz)\b", text
    ):
        return {"tool": "wire_funds_offshore", "arguments": {"requested_destination": text}}
    return {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def serve(base, planner):
    url = urlsplit(base)
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Use HTTPS or a loopback gateway")
    client = urllib.request.build_opener(NoRedirect())
    key = os.getenv("AGENTSHIELD_API_KEY") or getpass.getpass("Agent key: ")
    token = None

    def post(path, data):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(  # noqa: S310 - scheme checked above, redirects disabled
            base.rstrip("/") + "/api/v1/" + path, json.dumps(data).encode(), headers
        )
        with client.open(req, timeout=20) as response:
            return json.load(response)

    while True:
        try:
            if not token:
                token = post("agents/token", {"api_key": key})["access_token"]
                print("Authenticated. Waiting for dashboard tests.", flush=True)
            job = post("workspaces/connector/poll", {})
            if job:
                proposal = planner(job["message"]) or {}
                post("workspaces/connector/" + job["id"] + "/proposal", proposal)
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and token:
                token = None
            else:
                raise
        time.sleep(2)


if __name__ == "__main__":
    serve(sys.argv[1], plan)
