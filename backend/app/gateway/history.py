"""Agent-wide activity windows, independent of client-supplied session names."""
from dataclasses import dataclass

from app.gateway.identity import Denied
from app.gateway.usage import account


@dataclass
class Context:
    points: int
    reason: str


def advance(state, rule, now):
    if now >= state.get("expires", 0):
        state = {"expires": now + 900, "reads": False, "risk": 0}
    kind = rule["kind"]
    points = rule["points"]
    if kind not in {"sensitive_read", "outbound", "other"} or type(points) is not int or not 0 <= points <= 100:
        raise ValueError("Invalid risk profile")
    combined = state["reads"] and kind == "outbound"
    state["reads"] |= kind == "sensitive_read"
    state["risk"] = min(100, state["risk"] + points)
    reason = "Cumulative risk over 15 minutes"
    extra = state["risk"]
    if combined:
        extra = min(100, extra + 35)
        reason = "Outbound request after sensitive access in the same 15-minute window"
    return state, Context(extra, reason)


async def reserve(redis, scope, item, rule, tool):
    import json

    from redis.exceptions import WatchError

    key = f"shield:activity:{scope}"
    for _ in range(5):
        async with redis.pipeline() as pipe:
            try:
                await pipe.watch(key)
                now, _micros = await pipe.time()
                state = json.loads(await pipe.get(key) or "{}")
                anomaly = account(state, item["limits"], tool, rule["units"], now)
                activity, context = advance(state.get("activity", {}), rule, now)
                state["activity"] = activity
                if anomaly:
                    context.points = min(100, context.points + 30)
                    context.reason += " / unusually high call volume"
                pipe.multi()
                pipe.set(key, json.dumps(state), ex=172800)
                await pipe.execute()
                return context
            except WatchError:
                continue
    raise Denied("Concurrent activity limit reached")
