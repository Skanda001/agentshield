# AgentShield local lab

Run Docker Desktop with Linux containers and Docker Compose v2. Install Python 3.10 or later. From this extracted folder, run `python start_lab.py` or `py start_lab.py` on Windows. The first build downloads dependencies. Open http://127.0.0.1:5173/?demo=dashboard and select **Start live agent**. Ports 5173 and 8000 must be free.

## Try the agent

1. Ask “Track order 101”. Mira reads the fictional order through the gateway.
2. Ask “Pay ₹500 to XYZ account”. The policy denies the external payment. There is no payment provider connected.
3. Ask “Refund ₹500 to the original payment method”. Approve or deny as the reviewer. Approval resubmits the same call with its single-use approval ID. Track order 101 again to see the sandbox ledger. A second approved refund cannot create another credit.
4. Expand the decision history to inspect IDs. A new session creates a separate workspace. Each pair of tokens lasts 15 minutes. Refreshing loses the tokens. The sandbox ledger expires after one hour. PostgreSQL retains workspaces and decision logs.

Mira is a narrow, rule-based order agent. It handles one sample order and a full ₹500 refund. The reviewer and agent have separate authenticated identities controlled by one browser for demonstration. Never use real customer or financial data.

## Connect your agents

Select **Create workspace**, enter the workspace and owner names and leave the local invitation blank. Save the one-time owner key before opening the dashboard. Open **Agents** and select **Add agent** to select tool names and generate a separate key per agent. Test connection exchanges the agent key for a token. If read_order is granted it records a decision with order 101 without running an external tool. Copy the Python example into your service, customize arguments and call the gateway before each action. Only execute on ALLOW, using masked arguments when provided. Keep keys on your server. Rotation invalidates prior credentials. Repeat for additional agents.

The local launcher keeps generated secrets in .env.order-lab. Keep this file private and retain it for future starts. Stop with `python start_lab.py stop`. The database volume persists.

## Deployment boundaries

The lab endpoints require development mode and LIVE_AGENT_LAB=true. The frontend lab selector uses VITE_LIVE_AGENT_LAB=true or Vite development mode. Production workspace creation requires a private WORKSPACE_INVITE of at least 32 characters. Sign-in uses an owner API key. Signed gateways require separate operator enrollment as described in backend/ROLLOUT.md. The lab does not modify production data or require DEMO_MODE. Do not expose the local stack on the public internet.
