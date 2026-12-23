# AgentShield

Stop AI agents from taking risky actions without approval.

[**Try a prompt**](https://agentshield-eight.vercel.app/#run) · [**Open reviewer dashboard**](https://agentshield-eight.vercel.app/?demo=dashboard)

[![Mira’s reviewer dashboard shows one allowed order lookup, one blocked payment and a ₹500 refund awaiting approval](docs/reviewer-dashboard.png)](https://agentshield-eight.vercel.app/?demo=dashboard)

- **Check actions before they run.** Let a support agent look up an order while blocking a payment to an unrelated account.
- **Review sensitive requests.** Approve or reject a ₹500 refund to the original card in the sandbox. No money moves.
- **Trace decisions across agents.** See which agent called a tool, which rule applied and what the reviewer decided.

The first visit after inactivity may take about a minute. **Try a prompt** shows a labeled local preview if the API is unavailable. **Open reviewer dashboard** runs three sample requests through the gateway in a separate sandbox session.

## What the evaluation measures

Can the detector spot malicious instructions in a prompt? An earlier offline test combined rules and a classifier trained on 546 deepset prompts at a decision threshold of 0.60.

| Test set | Injections detected | Missed | Benign prompts flagged |
| --- | ---: | ---: | ---: |
| [deepset](https://huggingface.co/datasets/deepset/prompt-injections) | 39 of 60 | 21 | 0 of 56 (0.0%) |
| [xTRam1](https://huggingface.co/datasets/xTRam1/safe-guard-prompt-injection) | 557 of 648 | 91 | 929 of 1,400 (66.4%) |

The detector missed 21 attacks even on the test set with zero false alarms. On the external set it flagged about two thirds of benign prompts. That makes a model flag alone a poor reason to block a tool call.

These [saved results](frontend/src/evaluation.json) predate the latest detector changes. They measure prompt detection, not the percentage of unsafe actions prevented. For example, a payment to another account can be blocked by the support policy even when the message contains no injection. The external test excluded 12 duplicate or overlapping prompts.

## Protect a Python tool

Install the [Python SDK](backend/sdk/python_sdk) and set `AGENTSHIELD_API_URL` and `AGENTSHIELD_API_KEY` in the agent process. Use the registered tool identifier.

```python
from shield import protect

@protect(tool="delete_customer", resource_type="customer", data_classification="restricted")
async def delete_customer(customer_id: str):
    # This code NEVER executes if AgentShield returns BLOCK or HITL
    return await db.customers.delete(id=customer_id)
```

* **Safe calls (`ALLOW`)**: Pass through and execute normally.
* **Malicious calls (`BLOCK`)**: Raise `ShieldBlocked` with explanation; tool body is never executed.
* **Sensitive calls (`HITL`)**: Raise `ShieldEscalated` and route to the dashboard approval desk.

---

## 🚫 What AgentShield Does NOT Do

Understanding the boundaries is as important as the capabilities:

* **Does not sandbox tool execution** — it gates the *call* but cannot prevent a tool
  from causing side-effects if the host process is compromised before the call reaches the gateway.
* **Does not replace application-level RBAC** — AgentShield adds a runtime security layer;
  your tools still need their own permission checks.
* **Tail truncation is not detectable by default** — the hash chain detects modification and
  deletion of events within the visible window, but cannot detect a silent truncation of the
  newest events without a periodic signed checkpoint (documented in `limitations.md`).
* **Tool identity matters.** The [server catalog](backend/app/risk_engine/catalog.py) assigns actions and resources to exact tool identifiers. Unknown tools require review at minimum. Bind each identifier to the intended implementation in the host application.
* **SDK fail-open requires explicit opt-in** — the `@protect` decorator raises `ShieldError`
  by default when the gateway is unreachable. Pass `fail_closed=False` only for tools where
  availability matters more than security.

---

## 🛠️ System Architecture

| Tier | Technologies | Role |
| :--- | :--- | :--- |
| **Gateway & Backend** | FastAPI, Python 3.11+, SQLAlchemy 2 (async), Pydantic v2 | High-throughput security proxy, policy engine, and REST API |
| **Database & Cache** | PostgreSQL, Redis, Alembic | Persistent state, cryptographic audit ledger, rate limiting |
| **Frontend Management** | React 18/19, TypeScript, Vite, Tailwind CSS, TanStack Router & Query | Reviewer dashboard, charts, and operational controls |
| **Python SDK** | Python SDK with HTTPX | `@protect` decorator and HTTP client for external agents |
| **Deployment** | Vercel (Frontend), Render (Backend), Docker Compose | Full-stack cloud deployment |

---

## 🏁 Quickstart

### Run the sandbox with Docker Compose

With Python and Docker Compose installed, run these commands from the repository root.

```bash
python start_lab.py
```

Open the [local reviewer dashboard](http://127.0.0.1:5173/?demo=dashboard).

### Manual local setup

Start PostgreSQL and Redis, then copy [backend/.env.example](backend/.env.example) to `backend/.env`. Set the database and Redis URLs and use three different secrets of at least 32 characters each for `AGENTSHIELD_JWT_SECRET`, `AUDIT_HMAC_SECRET` and `API_KEY_HMAC_SECRET`.

#### 1. Backend Gateway
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
Backend API docs available at: `http://localhost:8000/docs`

#### 2. Frontend Dashboard
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## 🧪 Testing & Verification

Run the full security test suite (risk engine, policy evaluator, injection heuristics, PII masking):

```bash
cd backend
pytest tests/ -v
```

---

## 🛡️ License

MIT License. Designed with security-first engineering for autonomous AI ecosystems.