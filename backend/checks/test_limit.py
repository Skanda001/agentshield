import unittest
from unittest.mock import patch

from app.core.local_limit import permitted


class LimitTest(unittest.TestCase):
    def test_expiry(self):
        with patch("app.core.local_limit.monotonic", side_effect=[1, 2, 61]):
            self.assertTrue(permitted("test", 1, 60))
            self.assertFalse(permitted("test", 1, 60))
            self.assertTrue(permitted("test", 1, 60))
