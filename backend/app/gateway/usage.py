"""Reserve configured cost units before a decision. Count attempts, including retries."""
from math import sqrt

from app.gateway.identity import Denied


def account(state, limits, tool, units, now):
    calls, budget, repeats = (limits[k] for k in ("calls_per_minute", "daily_units", "consecutive"))
    if any(type(n) is not int or n <= 0 for n in (calls, budget, repeats, units)):
        raise ValueError("Limits and tool costs must be positive integers")
    usage = state.setdefault("usage", {})
    day, minute = now // 86400, now // 60
    if usage.get("day") != day:
        usage.update(day=day, used=0)
    if usage.get("minute") != minute:
        if "minute" in usage:
            # Welford's online mean and variance across completed active minutes.
            count = usage.get("samples", 0) + 1
            mean = usage.get("mean", 0.0)
            delta = usage["calls"] - mean
            mean += delta / count
            usage.update(samples=count, mean=mean,
                         m2=usage.get("m2", 0.0) + delta * (usage["calls"] - mean))
        usage.update(minute=minute, calls=0, last=None, repeats=0)
    consecutive = usage["repeats"] + 1 if tool == usage["last"] else 1
    if usage["used"] + units > budget:
        raise Denied("Daily agent budget reached")
    if usage["calls"] >= calls or consecutive > repeats:
        raise Denied("Agent call or repetition limit reached")
    usage.update(used=usage["used"] + units, calls=usage["calls"] + 1,
                 last=tool, repeats=consecutive)
    if usage.get("samples", 0) < 20:
        return False
    sigma = sqrt(max(0, usage["m2"]) / (usage["samples"] - 1))
    return usage["calls"] > usage["mean"] + 3 * max(1, sigma)
