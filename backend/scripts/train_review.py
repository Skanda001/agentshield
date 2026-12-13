"""Train offline from curated, de-identified JSONL. Do not publish learned vocabulary."""
import json
import sys
import unicodedata

from app.detection.injection.context import train

if __name__ == "__main__":
    rows = (json.loads(unicodedata.normalize("NFKC", line)) for line in sys.stdin if line.strip())
    json.dump(train(rows), sys.stdout, ensure_ascii=False)
