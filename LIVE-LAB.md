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

## Test a connected agent in the dashboard

1. With the lab running, open http://127.0.0.1:5173/login?create=workspace and create a workspace. Save the owner key. In Agents, add a dedicated test agent named Support. Select read_order, refund_order and wire_funds_offshore for the sample only. Save the separate agent key.
2. Under Attach a Python agent, download the connector. Run it from your Downloads folder with `python connect_agent.py http://127.0.0.1:8000`. Enter the agent key at the hidden prompt. Keep the process open. For an existing agent, choose Open playground in Agents.
3. Once online, select a sample or enter text and click Run test. Try Track order 101, Refund ₹500 or Pay ₹500 to XYZ account. The sample uses narrowly defined rules. Unrecognized messages may produce no proposal. Approving a test records a review only.
4. To attach your own planner, replace plan(message) in the downloaded file. Return a dictionary such as `{"tool":"search_docs","arguments":{"query":message}}` or an empty dictionary for no tool. Grant the matching tool on a dedicated identity. Keep execution disabled in your planner. Only use synthetic data. The connector runs on your machine and any code you add there has your local permissions.
5. Stop with Ctrl+C. Heartbeats expire after 12 seconds. Each agent supports one outstanding test for up to 60 seconds. The latest result stays in the playground for five minutes. Decisions, approvals and audit history persist in the workspace. Use the separate production gateway integration for real enforcement. This connector targets the local lab without a static signing registry.

To repeat the browser check, run `python tests/playground_smoke.py` from backend with httpx, Playwright and Chromium installed against a disposable running lab. It creates two workspaces.
