import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.run_red_team import CategoryResult, save_results


class ReportingTest(unittest.TestCase):
    def test_denominators(self):
        sample = CategoryResult("benign")
        for outcome, latency in [("ALLOW", 2), ("HITL", 10), ("ERROR", 500)]:
            sample.record(outcome, latency)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "output.json"
            save_results({"benign": sample}, path)
            row = json.loads(path.read_text())["benign"]
        self.assertEqual(row["false_positive_rate"], .5)
        self.assertEqual(row["block_rate"], 0)
        self.assertEqual(row["review_rate"], .5)
        self.assertEqual(row["p95_latency_ms"], 10)
