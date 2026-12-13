import unittest
from types import SimpleNamespace

from app.gateway.identity import Denied
from app.gateway.registry import resolve


class RegistryTest(unittest.TestCase):
    def test_exact_grants(self):
        rule = dict(resource="customer", scope="read:customer", allowed=["region"],
                    required=["region"], values={"region": ["west"]}, classification="restricted")
        item = {"tools": {"read_customer": rule}}
        call = SimpleNamespace(tool="read_customer", resource_type=None, arguments={"region": "west"})
        with self.assertRaises(Denied):
            resolve(item, call, [])
        scopes = ["read:customer"]
        resolve(item, call, scopes)
        self.assertEqual(call.data_classification, "restricted")
        for args in [{}, {"region": "east"}, {"region": "west", "unexpected": True}]:
            call.arguments = args
            with self.assertRaises(Denied):
                resolve(item, call, scopes)
        call.tool = "unknown"
        with self.assertRaises(Denied):
            resolve(item, call, scopes)
