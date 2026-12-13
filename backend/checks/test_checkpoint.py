import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from scripts.checkpoint import checkpoint


class CheckpointTest(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, AGENTSHIELD_CHECKPOINT_KEY="x" * 32)
    async def test_tail(self):
        with TemporaryDirectory() as folder, patch("scripts.checkpoint.AsyncSessionLocal") as session, \
                patch("scripts.checkpoint.verify_chain", new_callable=AsyncMock) as verify:
            verify.return_value = SimpleNamespace(valid=True, verified_events=2)
            db = session.return_value.__aenter__.return_value
            row = SimpleNamespace(seq=2, hash="test")
            db.scalar.return_value = db.get.return_value = row
            path = Path(folder) / "checkpoint.json"
            await checkpoint("write", path)
            await checkpoint("check", path)
            db.get.return_value = None
            with self.assertRaisesRegex(ValueError, "missing"):
                await checkpoint("check", path)
            path.write_text(path.read_text().replace("test", "edited"))
            with self.assertRaisesRegex(ValueError, "signature"):
                await checkpoint("check", path)
