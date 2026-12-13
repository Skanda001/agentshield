"""Create or check a signed global audit anchor kept outside the database."""
import argparse
import asyncio
import hashlib
import hmac
import json
import os
from pathlib import Path

from sqlalchemy import select

from app.audit.verifier import verify_chain
from app.core.crypto import canonical_json
from app.db.models.audit_log import AuditLog
from app.db.session import AsyncSessionLocal


def sign(anchor, key):
    if len(key) < 32:
        raise ValueError("Use a separate checkpoint key of at least 32 bytes")
    return hmac.new(key, canonical_json(anchor).encode(), hashlib.sha256).hexdigest()


async def checkpoint(mode, path):
    key = os.environ["AGENTSHIELD_CHECKPOINT_KEY"].encode()
    async with AsyncSessionLocal() as db:
        tail = await db.scalar(select(AuditLog).order_by(AuditLog.seq.desc()).limit(1))
        if not tail:
            raise ValueError("No audit events")
        if mode == "check":
            saved = json.loads(path.read_text(encoding="utf-8"))
            anchor = saved["anchor"]
            if not hmac.compare_digest(sign(anchor, key), saved["signature"]):
                raise ValueError("Checkpoint signature mismatch")
            row = await db.get(AuditLog, anchor["seq"])
            if not row or row.hash != anchor["hash"]:
                raise ValueError("Saved audit event missing or changed")
        result = await verify_chain(db, to_seq=tail.seq)
        if not result.valid:
            raise ValueError(f"Audit chain failed at {result.broken_at_seq}: {result.reason}")
        if mode == "write":
            anchor = {"seq": tail.seq, "hash": tail.hash}
            record = {"anchor": anchor, "signature": sign(anchor, key)}
            with path.open("x", encoding="utf-8") as stream:
                json.dump(record, stream)
        print(f"Verified {result.verified_events} audit events through sequence {tail.seq}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["write", "check"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    asyncio.run(checkpoint(args.mode, args.path))
