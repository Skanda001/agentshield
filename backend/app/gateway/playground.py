"""Closed set of fictional tools. Never dispatch names supplied by a model."""

READ = {"order_id": "101"}
REFUND = {**READ, "amount": 500, "destination": "original"}


def eligible(job):
    decision = job["decision"]
    if decision.get("masked") or not job.get("sandbox"):
        return False
    args = job["arguments"]
    if decision["tool"] == "read_order":
        return args == READ
    return decision["tool"] == "refund_order" and args == REFUND and type(args.get("amount")) is int


async def execute(redis, key, job, decision, *, resumed=False):
    if decision.verdict != "ALLOW" or decision.masked or not eligible(job):
        return None
    if decision.tool != job["decision"]["tool"]:
        return None
    ledger = key + ":refund:101"
    if decision.tool == "read_order":
        status = "₹500 refunded to original card" if await redis.exists(ledger) else "₹500 paid"
        return "Order 101 · Wireless keyboard · Delivered · " + status
    if (
        resumed
        and decision.approval_id
        and str(decision.approval_id) == job["decision"]["approval_id"]
    ):
        created = await redis.set(ledger, str(decision.decision_id), ex=3600, nx=True)
        return (
            "₹500 refunded to original card"
            if created
            else "Already refunded · No duplicate credit"
        )
    return None
