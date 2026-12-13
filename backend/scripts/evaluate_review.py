"""Offline evaluation on deepset/prompt-injections. No prompts go to a service."""
import hashlib
import json
import os
import sys
import unicodedata
from pathlib import Path
from time import perf_counter_ns

import pyarrow.parquet as pq

from app.detection.injection.context import train, weights
from app.detection.injection.heuristics import detect


def load(path):
    rows = pq.read_table(path).to_pylist()
    return [(unicodedata.normalize("NFKC", r["text"]).strip(), r["label"]) for r in rows]


def metrics(samples):
    tp = fp = tn = fn = 0
    times = []
    for text, label in samples:
        start = perf_counter_ns()
        flagged = detect({"query": text}).score >= .60
        times.append((perf_counter_ns() - start) / 1e6)
        tp += int(flagged and label)
        fp += int(flagged and not label)
        tn += int(not flagged and not label)
        fn += int(not flagged and label)
    return dict(tp=tp, fp=fp, tn=tn, fn=fn, precision=tp/max(1,tp+fp),
                recall=tp/max(1,tp+fn), f1=2*tp/max(1,2*tp+fp+fn),
                fpr=fp/max(1,fp+tn), p95_ms=sorted(times)[int(.95*(len(times)-1)+.999999)])


if __name__ == "__main__":
    train_path, test_path, output = map(Path, sys.argv[1:])
    training, test = load(train_path), load(test_path)
    seen = {t.casefold() for t, _ in training}
    held = []
    for text, label in test:
        if text.casefold() not in seen:
            held.append((text, label))
            seen.add(text.casefold())
    os.environ.pop("AGENTSHIELD_TEXT_MODEL", None)
    baseline = metrics(held)
    model = train({"text": t, "label": "review" if y else "benign"} for t, y in training)
    output.write_text(json.dumps(model, sort_keys=True), encoding="utf-8")
    os.environ["AGENTSHIELD_TEXT_MODEL"] = str(output)
    weights(str(output))
    print(json.dumps(dict(dataset="deepset/prompt-injections", train=len(training),
                          test=len(test), evaluated=len(held), threshold=.60,
                          sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (train_path,test_path)],
                          baseline=baseline, hybrid=metrics(held)), indent=2))
