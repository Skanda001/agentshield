import unittest

from app.gateway.history import advance


class WindowTest(unittest.TestCase):
    def test_sequence(self):
        state, _ = advance({}, dict(kind="sensitive_read", points=2), 10)
        outbound = dict(kind="outbound", points=3)
        state, ctx = advance(state, outbound, 25)
        self.assertEqual(ctx.points, 40)
        self.assertEqual(advance({}, outbound, 25)[1].points, 3)
        self.assertEqual(advance(state, outbound, 910)[1].points, 3)
