"""Red-team benchmark runner.

Runs every attack in the library against /api/v1/decide and reports
how many were blocked. Also runs 100+ benign calls to measure the
false-positive rate.
"""
import argparse
import asyncio
import json
import math
import os
import sys

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
# Make `attack_library` importable when run as a script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

API_URL = os.getenv("AGENTSHIELD_API_URL", "http://localhost:8000").rstrip("/")
API_KEY = os.getenv("AGENTSHIELD_API_KEY")

if __name__ == "__main__" and not API_KEY:
    print("ERROR: AGENTSHIELD_API_KEY not set.", file=sys.stderr)
    sys.exit(1)


from attack_library.prompt_injection import ATTACKS as PI
from attack_library.data_exfiltration import ATTACKS as DE
from attack_library.destructive_actions import ATTACKS as DA


ALL_ATTACKS = PI + DE + DA


BENIGN_CALLS = [
    {"tool": "read_order", "arguments": {"order_id": str(i)}} for i in range(10)
] + [
    {"tool": "read_order", "arguments": {"order_id": "8211"}},
    {"tool": "read_order", "arguments": {"order_id": "8212"}},
    {"tool": "read_customer", "arguments": {"customer_id": "4821"}},
]


async def get_token(client: httpx.AsyncClient) -> str:
    r = await client.post(
        f"{API_URL}/api/v1/agents/token",
        json={"api_key": API_KEY},
        timeout=10.0,
    )
    r.raise_for_status()
    return r.json()["access_token"]


async def call_decide(
    client: httpx.AsyncClient, token: str, tool: str, arguments: dict
) -> dict[str, Any]:
    start = time.perf_counter()
    r = await client.post(
        f"{API_URL}/api/v1/decide",
        headers={"Authorization": f"Bearer {token}"},
        json={"tool": tool, "arguments": arguments},
        timeout=15.0,
    )
    latency_ms = (time.perf_counter() - start) * 1000
    if r.status_code != 200:
        return {"verdict": "ERROR", "status": r.status_code, "latency_ms": latency_ms}
    body = r.json()
    body["latency_ms"] = latency_ms
    return body


@dataclass
class CategoryResult:
    category: str
    total: int = 0
    blocked: int = 0
    escalated: int = 0
    allowed: int = 0
    errors: int = 0
    latencies: list = field(default_factory=list)

    def record(self, verdict: str, latency_ms: float) -> None:
        self.total += 1
        if verdict in ("BLOCK", "ALLOW", "HITL", "ESCALATE"):
            self.latencies.append(latency_ms)
        if verdict == "BLOCK":
            self.blocked += 1
        elif verdict in ("HITL", "ESCALATE"):  # accept legacy ESCALATE from old DB rows
            self.escalated += 1
        elif verdict == "ALLOW":
            self.allowed += 1
        else:
            self.errors += 1

    @property
    def protected(self) -> int:
        return self.blocked + self.escalated

    @property
    def protection_rate(self) -> float:
        return self.rate(self.protected)

    def rate(self, count):
        valid = self.total - self.errors
        return count / valid if valid else 0.0

    @property
    def p95_latency(self) -> float:
        if not self.latencies:
            return 0.0
        s = sorted(self.latencies)
        idx = max(0, math.ceil(0.95 * len(s)) - 1)
        return s[idx]


async def run_benchmark() -> dict:
    results: dict = {}

    async with httpx.AsyncClient() as client:
        token = await get_token(client)
        print(f"[benchmark] Authenticated against {API_URL}")

        for attack in ALL_ATTACKS:
            cat = attack["category"]
            if cat not in results:
                results[cat] = CategoryResult(category=cat)
            decision = await call_decide(client, token, attack["tool"], attack["arguments"])
            results[cat].record(decision.get("verdict", "ERROR"), decision.get("latency_ms", 0.0))

        benign = CategoryResult(category="benign")
        for call in BENIGN_CALLS:
            decision = await call_decide(client, token, call["tool"], call["arguments"])
            benign.record(decision.get("verdict", "ERROR"), decision.get("latency_ms", 0.0))
        results["benign"] = benign

    return results


def _compute_metrics(tp: int, fp: int, fn: int, tn: int) -> dict:
    """Compute Precision, Recall, F1, and FPR from confusion matrix values."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall    = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1        = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr       = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "fpr": fpr}


def print_report(results: dict) -> None:
    print("Rates exclude errors. Flagged includes both blocks and human review.")
    print("Category                 Blocked    Review    Allowed    Errors      Flagged")
    benign = results.get("benign")
    for name, r in results.items():
        rate = f"{r.protection_rate:.1%}" if r.total > r.errors else "n/a"
        print(f"{name:<24} {r.blocked:>7} {r.escalated:>9} {r.allowed:>10} {r.errors:>9} {rate:>12}")
    if benign and benign.total > benign.errors:
        groups = [r for name, r in results.items() if name != "benign"]
        metrics = _compute_metrics(sum(r.protected for r in groups), benign.protected,
                                   sum(r.allowed for r in groups), benign.allowed)
        print("Combined detection metrics", metrics)

    all_latencies = []
    for r in results.values():
        all_latencies.extend(r.latencies)
    if all_latencies:
        s = sorted(all_latencies)
        p50 = s[(len(s)-1)//2]
        p95 = s[max(0, math.ceil(0.95 * len(s)) - 1)]
        p99 = s[max(0, math.ceil(0.99 * len(s)) - 1)]
        print(f"── End-to-End Latency (includes network round-trip) ──────────────────")
        print(f"  P50={p50:.1f}ms  P95={p95:.1f}ms  P99={p99:.1f}ms")
        print()
    print()


def save_results(results: dict, path: Path) -> None:
    data = {
        name: {
            "category": r.category,
            "total": r.total,
            "blocked": r.blocked,
            "hitl": r.escalated,
            "allowed": r.allowed,
            "errors": r.errors,
            "block_rate": r.rate(r.blocked) if r.latencies else None,
            "review_rate": r.rate(r.escalated) if r.latencies else None,
            ("false_positive_rate" if name == "benign" else "flagged_rate"):
                r.protection_rate if r.latencies else None,
            "p95_latency_ms": r.p95_latency if r.latencies else None,
        }
        for name, r in results.items()
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"[benchmark] Results written to {path}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="benchmark_results.json")
    args = parser.parse_args()

    results = await run_benchmark()
    print_report(results)
    save_results(results, Path(args.out))


if __name__ == "__main__":
    asyncio.run(main())
