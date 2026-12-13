import asyncio
import unittest
from types import SimpleNamespace

from shield.decorator import protect
from shield.exceptions import ShieldError
from shield.models import Decision


class MaskTest(unittest.TestCase):
    def test_mask(self):
        data = dict(decision_id="1", verdict="ALLOW", risk_score=0, tool="send",
                    action="send", masked=True, masked_arguments={"text": "hidden"})
        client = SimpleNamespace(decide=lambda **kw: Decision.from_dict(data))

        @protect(client=client)
        def send(text):
            return text

        @protect(client=client)
        async def forward(text):
            return text

        self.assertEqual(send("private"), "hidden")
        self.assertEqual(asyncio.run(forward(text="private")), "hidden")
        data["masked_arguments"] = None
        with self.assertRaises(ShieldError):
            send("private")

    def test_explicit_refusal_always_stops_execution(self):
        from unittest.mock import patch
        from shield.client import ShieldClient
        from shield.exceptions import ShieldBlocked

        client = ShieldClient(api_key="test")
        client._cached_token = "test"

        @protect(client=client, fail_closed=False)
        def send(text):
            self.fail("Refused tool ran")

        with patch("shield.client.httpx.post", return_value=SimpleNamespace(status_code=403)):
            with self.assertRaises(ShieldBlocked):
                send("private")
