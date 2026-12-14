"""Shared short-lived connector state. The database clock controls all leases."""

from sqlalchemy import text


class Mailbox:
    def __init__(self, db):
        self.db = db

    async def get(self, slot):
        return await self.db.scalar(
            text(
                "SELECT payload FROM playground_state WHERE slot=:slot AND expires>clock_timestamp()"
            ),
            {"slot": slot},
        )

    async def exists(self, slot):
        return await self.get(slot) is not None

    async def set(self, slot, value, *, ex, nx=False, commit=True):
        result = await self.db.scalar(
            text("""
            INSERT INTO playground_state(slot,payload,expires)
            VALUES (:slot,:value,clock_timestamp()+:ttl * interval '1 second')
            ON CONFLICT (slot) DO UPDATE SET payload=excluded.payload,expires=excluded.expires
            WHERE NOT :exclusive OR playground_state.expires<=clock_timestamp()
            RETURNING true
        """),
            {"slot": slot, "value": value, "ttl": ex, "exclusive": nx},
        )
        if commit:
            await self.db.commit()
        return bool(result)

    async def begin(self, key, job_id, payload):
        await self.db.execute(
            text("""
            DELETE FROM playground_state WHERE slot IN (
              SELECT slot FROM playground_state WHERE expires<=now()
              ORDER BY expires LIMIT 100 FOR UPDATE SKIP LOCKED)
        """)
        )
        if not await self.set(key + ":busy", job_id, ex=60, nx=True, commit=False):
            await self.db.rollback()
            return False
        await self.set(key, payload, ex=60)
        return True

    async def finish(self, key, job_id, payload):
        claimed = await self.db.scalar(
            text("""
            DELETE FROM playground_state WHERE slot=:slot AND payload=:id
            AND expires>clock_timestamp() RETURNING true
        """),
            {"slot": key + ":busy", "id": job_id},
        )
        if claimed:
            await self.set(key, payload, ex=300, commit=False)
        await self.db.commit()

    async def replace(self, key, previous, payload):
        await self.db.execute(
            text("""
            UPDATE playground_state SET payload=:value WHERE slot=:key
            AND payload=:previous AND expires>clock_timestamp()
        """),
            {"key": key, "previous": previous, "value": payload},
        )
        await self.db.commit()
