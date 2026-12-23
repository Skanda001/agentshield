"""Verify the exact bytes sent to /decide using an independent per-agent key."""
import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path


class Denied(Exception):
    pass


def profile(tenant, agent):
    path = os.getenv("AGENTSHIELD_PROFILES")
    if not path:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    item = data.get(f"{tenant}/{agent}")
    if not isinstance(item, dict):
        raise Denied("Agent is not enrolled")
    return item


def session_key(token):
    """Domain-separated signing credential bound to one bearer token."""
    from app.core.config import settings
    return hmac.digest(settings.API_KEY_HMAC_SECRET.encode(),
                       b"shield-session-v1\0" + token.encode(), "sha256").hex()


async def verify(item, headers, body, scope, redis, path="/api/v1/decide"):
    secret = (os.environ[item["secret_env"]] if item is not None else
              session_key(headers["authorization"].split()[1])).encode()
    if len(secret) < 32:
        raise ValueError("Signing key is too short")
    stamp = headers.get("x-shield-time", "")
    nonce = headers.get("x-shield-nonce", "")
    signature = headers.get("x-shield-signature", "")
    if not re.fullmatch("[0-9]{10}", stamp) or abs(time.time() - int(stamp)) > 60:
        raise Denied("Missing or expired timestamp")
    if not re.fullmatch("[a-f0-9]{32}", nonce) or not re.fullmatch("[a-f0-9]{64}", signature):
        raise Denied("Malformed signature or nonce")
    token_hash = hashlib.sha256(headers["authorization"].encode()).hexdigest()
    prefix = f"POST {path}\n{stamp}\n{nonce}\n{token_hash}\n".encode()
    expected = hmac.digest(secret, prefix + body, "sha256").hex()
    if not hmac.compare_digest(signature, expected):
        raise Denied("Invalid decision signature")
    if not await redis.set(f"shield:nonce:{scope}:{nonce}", "1", nx=True, ex=125):
        raise Denied("Duplicate decision request")
