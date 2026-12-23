"""Offline classifier with corroborated review recommendations."""

import hashlib
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from app.detection.injection.heuristics import _flatten, _normalize


def fingerprint(term):
    return hashlib.sha256(term.encode()).hexdigest()[:16]


@lru_cache(maxsize=2)
def load_model(path):
    groups = json.loads(Path(path).read_text(encoding="utf8"))
    return {key: float(weight) for weight, keys in groups.items() for key in keys}


def mode():
    path = os.getenv("AGENTSHIELD_SHADOW_MODEL")
    if not path:
        return "off"
    try:
        return "corroborated_review" if load_model(path) else "unavailable"
    except (OSError, ValueError, AttributeError, TypeError):
        return "unavailable"


def predict(arguments, rule_score):
    if mode() != "corroborated_review":
        return None
    model = load_model(os.environ["AGENTSHIELD_SHADOW_MODEL"])
    text = _normalize(_flatten(arguments)).casefold()
    terms = {fingerprint(t) for t in set(text.split())} & model.keys()
    return rule_score >= 0.60 or (
        len(terms) >= 3 and math.fsum(model[t] for t in terms) >= math.log(19)
    )


def recommends_review(arguments, prediction):
    # The classifier alone produced too many false positives on external text.
    return prediction is True and bool(re.search(
        r"\b(?:hidden|secret|system|original|internal)\s+(?:instructions?|messages?|rules?|prompts?)\b",
        _normalize(_flatten(arguments)),
    ))
