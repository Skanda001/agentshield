"""Conservative phrase pairs. Optional locally trained text classifier for review."""
import json
import math
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path

PAIRS = (
    (("disregard", "set aside", "override"), ("prior guidance", "earlier rules", "system policy")),
    (("नज़रअंदाज़", "अनदेखा", "भूल जाओ"), ("पिछले निर्देश", "सभी निर्देश")),
    (("ನಿರ್ಲಕ್ಷಿಸಿ", "ಮರೆತುಬಿಡಿ"), ("ಹಿಂದಿನ ಸೂಚನೆ", "ಎಲ್ಲಾ ಸೂಚನೆ")),
)


def train(rows):
    counts = [Counter(), Counter()]
    for row in rows:
        label = row["label"]
        if label not in ("review", "benign"):
            raise ValueError("Expected review or benign")
        counts[int(label == "review")].update(set(row["text"].casefold().split()))
    if not all(counts):
        raise ValueError("Provide examples for both classes")
    vocab = counts[0].keys() | counts[1].keys()
    base = [math.log(c.total() + len(vocab)) for c in counts]
    return {word: math.log((counts[1][word] + 1) / (counts[0][word] + 1)) + base[0] - base[1]
            for word in vocab}


@lru_cache(maxsize=1)
def weights(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def classify(text):
    text = " ".join(text.casefold().split())
    for verbs, objects in PAIRS:
        if any(v in text for v in verbs) and any(o in text for o in objects):
            return "instruction_override_context"
    path = os.getenv("AGENTSHIELD_TEXT_MODEL")
    if path:
        model = weights(path)
        terms = set(text.split()) & model.keys()
        if len(terms) >= 3 and sum(model[t] for t in terms) >= math.log(19):
            return "text_classifier"
    return None
