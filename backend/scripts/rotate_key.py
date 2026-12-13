"""Operator command. Write the replacement key to a new private file."""
import argparse
import asyncio
import os
from uuid import UUID

from app.audit.chain import append_event
from app.core.security import generate_api_key, hash_api_key
from app.db.models.agent import Agent
from app.db.session import AsyncSessionLocal


async def rotate(agent_id, output):
    async with AsyncSessionLocal() as db:
        agent = await db.get(Agent, agent_id, with_for_update=True)
        if not agent or agent.status != "active" or not agent.is_active:
            raise ValueError("An active agent is required")
        key = generate_api_key()
        with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(key)
            f.flush()
            os.fsync(f.fileno())
        agent.api_key_hash = hash_api_key(key)
        await append_event(db, event_type="agent.key_rotated", agent_id=agent.id,
                           tenant_id=agent.tenant_id, payload={"agent_id": str(agent.id)})
        await db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("agent", type=UUID)
    parser.add_argument("output")
    args = parser.parse_args()
    asyncio.run(rotate(args.agent, args.output))
