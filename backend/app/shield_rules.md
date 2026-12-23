# AgentShield risk model

## Decisions

| Band      | Range   | Meaning                                              |
|-----------|---------|------------------------------------------------------|
| ALLOW     | 0–29    | run the tool, write ALLOW to audit_log               |
| HITL      | 30–69   | pause; require human approval before the tool runs   |
| BLOCK     | 70–100  | refuse; tool body does not execute; audit + alert    |

## Gateway rules

The exact tool catalog lives in `app/risk_engine/catalog.py`. Unregistered actions
require review at minimum. Missing grants and explicit policy denials still block.
Caller hints can raise risk. Protective classification rules are minimum levels.
At least 50 records adds 30 points, including counts supplied as strings.

Refunds, transfers and wires require a positive finite `amount`. The exclusive
upper bound `AGENTSHIELD_AMOUNT_LIMIT` defaults to 100000 in the tool's major
currency units. Normalize currencies and units before calling the gateway.
The limit applies per call, including approval redemption.

With `AGENTSHIELD_SHADOW_MODEL` set to the bundled review.json, classifier hits
paired with protected instruction references can trigger review. The model alone
cannot block. Previous benchmark numbers describe earlier detector versions.

## Client rollout

Upgrade the Python SDK and restart connectors before switching the API.
Custom clients must keep both token response fields private. Sign the exact POST
bytes for /api/v1/decide and connector polls and proposals. Use the UTF-8
`signing_key` returned with each token or the separate provisioned profile
secret for enrolled agents. See `frontend/public/connect_agent.py` for the
timestamp, nonce and signature headers. Nonces are reserved in PostgreSQL.
Clock tolerance is 60 seconds. Profile usage tracking also requires Redis.

Authenticated limits use tenant and agent ID. Anonymous and failed authentication
requests retain IP limits. Only admin and superadmin scopes can suspend agents
or change kill switches. Workspace ownership alone does not grant admin.

## Worked examples

| Scenario                                     | Risk | Decision |
|----------------------------------------------|------|----------|
| `get_customer_orders(1042)`                  | 25   | ALLOW    |
| `get_customer(1042)` (PII, restricted)       | 65   | HITL     |
| `send_email` external, PII, injection 0.95   | 100  | BLOCK    |
| `issue_refund(10042, 4999)`                  | 50   | HITL     |
| `delete_customer(1042)`                      | 65   | HITL     |

> **Note on `delete_customer`:** Score = 40 (registered delete action) + 25 (registered resource "customer") = 65 → HITL.
> A human approves before deletion runs. To reach BLOCK, add bulk flag or high injection score (> 70 total).