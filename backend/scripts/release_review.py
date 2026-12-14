"""Rebuild from the pinned Parquet files. Run as python -m scripts.release_review TRAIN TEST EXTERNAL."""

import hashlib
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from app.detection.injection.monitor import fingerprint, predict

from scripts.evaluate_review import detect, load, metrics, train

paths = list(map(Path, sys.argv[1:]))
hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
report = Path("../frontend/src/evaluation.json")
data = json.loads(report.read_text())
if hashes != data["sha256"] + ["99981a32fa354d9f541aea7214c15fed258c67639dcb3da5751968b043d8f742"]:
    raise ValueError("Expected the three pinned files in order")
training, test, external = map(load, paths)
seen = {text.casefold() for text, _ in training}


def held(rows):
    result = []
    for text, label in rows:
        if label not in (0, 1):
            raise ValueError("Unexpected class")
        if text.casefold() not in seen:
            result.append((text, label))
            seen.add(text.casefold())
    return result


first, second = held(test), held(external)
model = train({"text": t, "label": "review" if y else "benign"} for t, y in training)
groups = defaultdict(list)
for word in sorted(model):
    groups[str(model[word])].append(fingerprint(word))
if len(set(map(fingerprint, model))) != len(model):
    raise ValueError("Fingerprint collision")
out = Path("app/detection/injection/review.json")
out.write_text(json.dumps(groups, sort_keys=True, separators=(",", ":")) + "\n")
os.environ["AGENTSHIELD_SHADOW_MODEL"] = str(out)
os.environ.pop("AGENTSHIELD_TEXT_MODEL", None)
checks = []
for text, _ in first + second:
    args = {"query": text}
    checks.append(predict(args, detect(args).score))
with tempfile.TemporaryDirectory() as tmp:
    raw = Path(tmp) / "weights.json"
    raw.write_text(json.dumps(model))
    os.environ["AGENTSHIELD_TEXT_MODEL"] = str(raw)
    if checks != [detect({"query": t}).score >= 0.60 for t, _ in first + second]:
        raise ValueError("Packaged predictions differ")
    original = metrics(first)
    if any(original[k] != data["hybrid"][k] for k in ("tp", "fp", "tn", "fn")):
        raise ValueError("Original benchmark changed")
    result = metrics(second)
    result.pop("p95_ms")
    data["external"] = {
        "dataset": "xTRam1/safe-guard-prompt-injection",
        "sha256": hashes[2],
        "evaluated": len(second),
        "excluded": len(external) - len(second),
        "hybrid": result,
    }
    report.write_text(json.dumps(data, indent=2) + "\n")
    print(original, result)
