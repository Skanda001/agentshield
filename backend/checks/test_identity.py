import os
import unittest
from unittest.mock import AsyncMock, patch

from app.gateway.identity import Denied, verify
from shield.client import ShieldClient


class IdentityTest(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, AGENTSHIELD_SIGNING_SECRET="z" * 32)
    async def test_signed_transport(self):
        client = ShieldClient(api_key="test")
        client._cached_token = "token"
        with patch("shield.client.httpx.post") as post:
            client._post_decision("https://example.invalid", {"tool": "order"})
        sent = post.call_args.kwargs
        headers = {k.lower(): v for k, v in sent["headers"].items()}
        redis = AsyncMock()
        redis.set.side_effect = [True, False]
        item = {"secret_env": "AGENTSHIELD_SIGNING_SECRET"}
        with self.assertRaises(Denied):
            await verify(item, headers, b"{}", "scope", redis)
        await verify(item, headers, sent["content"], "scope", redis)
        with self.assertRaises(Denied):
            await verify(item, headers, sent["content"], "scope", redis)
