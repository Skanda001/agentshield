"""HTTP client for AgentShield."""
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Optional

import httpx

from shield.exceptions import ShieldBlocked, ShieldConfigError, ShieldError
from shield.models import Decision


DEFAULT_API_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 10.0


class ShieldClient:
    """Client used by the @protect decorator. Reads env vars by default.

    env:
      AGENTSHIELD_API_URL   (default: http://localhost:8000)
      AGENTSHIELD_API_KEY   (required)
    """

    def __init__(
        self,
        *,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        self.api_url = (api_url or os.getenv("AGENTSHIELD_API_URL") or DEFAULT_API_URL).rstrip("/")
        self.api_key = api_key or os.getenv("AGENTSHIELD_API_KEY")
        self.timeout = timeout

        if not self.api_key:
            raise ShieldConfigError(
                "AGENTSHIELD_API_KEY is not set. "
                "Export it or pass api_key= to ShieldClient()."
            )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token()}",
            "Content-Type": "application/json",
        }

    def _token(self) -> str:
        # For simplicity the SDK exchanges the API key for a JWT on first use
        # and reuses it. Real SDKs cache + refresh; Tier 1 keeps it simple.
        cache = getattr(self, "_cached_token", None)
        if cache:
            return cache

        url = f"{self.api_url}/api/v1/agents/token"
        try:
            r = httpx.post(url, json={"api_key": self.api_key}, timeout=self.timeout)
        except httpx.HTTPError as e:
            raise ShieldError(f"Failed to reach AgentShield at {url}: {e}") from e

        if r.status_code != 200:
            raise ShieldBlocked(f"Token exchange refused (HTTP {r.status_code})")

        token = r.json().get("access_token")
        if not token:
            raise ShieldError("Token response missing access_token")

        self._signing_key = r.json().get("signing_key")
        self._cached_token = token
        return token

    def _post_decision(self, url, body):
        secret = os.getenv("AGENTSHIELD_SIGNING_SECRET")
        headers = self._headers()
        secret = secret or getattr(self, "_signing_key", None)
        if not secret:
            raise ShieldBlocked("Gateway did not issue a signing key")
        data = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
        stamp = str(int(time.time()))
        nonce = secrets.token_hex(16)
        token_hash = hashlib.sha256(headers["Authorization"].encode()).hexdigest()
        prefix = f"POST /api/v1/decide\n{stamp}\n{nonce}\n{token_hash}\n".encode()
        headers.update({
            "x-shield-time": stamp,
            "x-shield-nonce": nonce,
            "x-shield-signature": hmac.digest(secret.encode(), prefix + data, "sha256").hex(),
        })
        return httpx.post(url, content=data, headers=headers, timeout=self.timeout)

    def decide(
        self,
        *,
        tool: str,
        arguments: dict[str, Any],
        resource_type: Optional[str] = None,
        data_classification: Optional[str] = None,
    ) -> Decision:
        url = f"{self.api_url}/api/v1/decide"
        body = {
            "tool": tool,
            "arguments": arguments,
            "resource_type": resource_type,
            "data_classification": data_classification,
        }
        try:
            r = self._post_decision(url, body)
        except httpx.HTTPError as e:
            raise ShieldError(f"AgentShield unreachable: {e}") from e

        if r.status_code == 401:
            # Token expired — drop cache and retry once.
            self._cached_token = None
            r = self._post_decision(url, body)

        if r.status_code != 200:
            raise ShieldBlocked(f"Decision refused (HTTP {r.status_code})", tool=tool)

        return Decision.from_dict(r.json())

    def list_approvals(
        self,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List human approvals from AgentShield."""
        url = f"{self.api_url}/api/v1/approvals"
        params: dict[str, Any] = {"limit": limit}
        if status:
            params["status"] = status
        try:
            r = httpx.get(url, params=params, headers=self._headers(), timeout=self.timeout)
            if r.status_code == 401:
                self._cached_token = None
                r = httpx.get(url, params=params, headers=self._headers(), timeout=self.timeout)
            if r.status_code != 200:
                raise ShieldError(f"Failed to list approvals: {r.status_code} {r.text}")
            return r.json()
        except httpx.HTTPError as e:
            raise ShieldError(f"AgentShield unreachable: {e}") from e

    def get_approval(self, approval_id: str) -> dict[str, Any]:
        """Fetch a specific approval by its UUID."""
        url = f"{self.api_url}/api/v1/approvals/{approval_id}"
        try:
            r = httpx.get(url, headers=self._headers(), timeout=self.timeout)
            if r.status_code == 401:
                self._cached_token = None
                r = httpx.get(url, headers=self._headers(), timeout=self.timeout)
            if r.status_code != 200:
                raise ShieldError(f"Failed to get approval {approval_id}: {r.status_code} {r.text}")
            return r.json()
        except httpx.HTTPError as e:
            raise ShieldError(f"AgentShield unreachable: {e}") from e

    def decide_approval(
        self,
        approval_id: str,
        approved: bool,
        note: Optional[str] = None,
    ) -> dict[str, Any]:
        """Approve or deny a pending human approval.

        Note: ``decided_by`` is no longer accepted; the backend derives it
        from the authenticated principal (the JWT).
        """
        url = f"{self.api_url}/api/v1/approvals/{approval_id}/decide"
        body = {
            "approved": approved,
            "note": note or ("Approved via AgentShield SDK" if approved else "Denied via AgentShield SDK"),
        }
        try:
            r = httpx.post(url, json=body, headers=self._headers(), timeout=self.timeout)
            if r.status_code == 401:
                self._cached_token = None
                r = httpx.post(url, json=body, headers=self._headers(), timeout=self.timeout)
            if r.status_code != 200:
                raise ShieldError(f"Failed to decide approval {approval_id}: {r.status_code} {r.text}")
            return r.json()
        except httpx.HTTPError as e:
            raise ShieldError(f"AgentShield unreachable: {e}") from e

    def get_approval_for_decision(self, decision_id: str) -> Optional[dict[str, Any]]:
        """Find the pending approval associated with a decision_id."""
        approvals = self.list_approvals(status="pending", limit=50)
        target = str(decision_id)
        for app in approvals:
            if str(app.get("decision_id")) == target:
                return app
        # Fallback: check all recent approvals
        all_apps = self.list_approvals(limit=50)
        for app in all_apps:
            if str(app.get("decision_id")) == target:
                return app
        return None