import unittest

from app.gateway.identity import Denied
from app.gateway.usage import account


class UsageTest(unittest.TestCase):
    def test_cost_and_loop(self):
        limits = dict(calls_per_minute=3, consecutive=1, daily_units=2)
        state = {}
        account(state, limits, "read", 1, 0)
        with self.assertRaises(Denied):
            account(state, limits, "read", 1, 1)
        account(state, limits, "list", 1, 2)
        with self.assertRaises(Denied):
            account(state, limits, "read", 1, 61)
        account(state, limits, "read", 2, 86400)

    def test_learned_volume(self):
        limits = dict(calls_per_minute=12, consecutive=10, daily_units=100)
        state = {}
        for minute in range(20):
            self.assertFalse(account(state, limits, "read", 1, minute * 60))
        self.assertEqual([account(state, limits, "read", 1, 1200) for _ in range(5)],
                         [False, False, False, False, True])
