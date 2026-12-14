# AgentShield rollout guide

The changes target the FastAPI decision route and the Python SDK in `sdk/python_sdk`. They do not update every standalone demo client. Work from the backend directory. Stage the gateway and SDK together before switching clients. No production settings or credentials are included.

| Phase | What changed | What to check before rollout |
| --- | --- | --- |
| 1. Decisions and credentials | Masked arguments reach synchronous and asynchronous tools. Masking preserves stricter decisions. Approvals are checked against the agent, original request and kill switch. Redis outages use a bounded local IP limit. | Reissue existing JWTs. Exercise your tools with masked fields and confirm expected behavior. Check trusted proxy configuration. |
| 2. Signed requests and registry | Optional per-agent HMAC signing covers the exact decision body, route, bearer token, timestamp and single-use nonce. Server profiles define allowed tools. | Enroll every client, sync clocks and provision separate keys. Verify duplicate requests are rejected. |
| 3. Permissions and history | Check database scopes, tool arguments, resource and classification. Preserve custom policies and require write permission. Score related calls in a 15-minute window. | Review staff scopes and existing policy versions. Tune weights for agents that handle several tasks at once. |
| 4. Behavior and budgets | Estimate cost per tool, limit loops and bursts, learn activity volume, recognize selected English, Hindi and Kannada instructions, and optionally load trained text weights. | Calibrate using representative traffic and independently labeled samples. Compare reviews and false positives before enabling learned weights. |
| 5. Audit and validation | Create independently signed audit checkpoints. Separate blocks, reviews, errors and benign false positives in reports. | Arrange external checkpoint storage and scheduled verification. Run integration tests and record fresh benchmarks in staging. |

## 1. Update the gateway and SDK

Existing JWTs lack a credential version. Clients must obtain fresh tokens after upgrade. The signed SDK retries token expiry once. The API checks the current key version on authenticated requests. New demo WebSocket connections also check it. Existing open streams are not disconnected automatically.

An operator with database access can rotate one active agent's API key using
`python -m scripts.rotate_key AGENT_UUID /private/new-agent-key`. Use a new private destination outside the repository. Confirm a successful commit before distributing the file through a secret manager. The command invalidates the previous API key and its versioned tokens. Rotate the independent signing secret separately.

Masking changes actual tool inputs, including recognized email addresses. Use a destination identifier when a tool needs a routable address. Review tools with custom objects and variadic arguments before rollout. Raw processing still occurs inside the gateway. The mask rules do not guarantee identification of all sensitive material.

## 2. Enroll agents in staging

1. Copy [profiles.example.json](profiles.example.json) to an operator-controlled file. Replace each tenant/agent pair with real database UUIDs. Set the gateway process variable `AGENTSHIELD_PROFILES` to its absolute path. Update this file atomically.
2. Generate a different random secret for each agent with at least 32 bytes of entropy. Inject the same encoded value into the gateway variable named by `secret_env` and the matching SDK process variable `AGENTSHIELD_SIGNING_SECRET`. Keep API keys separate. Use TLS.
3. Supply the agent's existing API URL and API key. Both the database scopes and profile must grant the requested tool. The example numbers are starting values. Use `other`, `sensitive_read` or `outbound` for each tool's kind. Allowed and required fields operate at the top level. Optional `values` restricts named fields to specific strings.
4. Send a known permitted request. Verify that an unregistered tool, unsigned request and replay return HTTP 403. A missing prerequisite such as Redis returns HTTP 503 for enrolled decisions. The ordinary IP limit falls back to local worker counters. Those counters cannot replace the shared replay store.

**Compatibility switch** — without the gateway profile path, unsigned legacy requests work and profile-based restrictions, history and quotas are inactive. Signed clients reject a mismatched rollout. With a profile path, every caller of POST /api/v1/decide must be enrolled and sign each request. This includes dashboard and benchmark callers that use that endpoint. Internal calls to the Python pipeline do not pass through the HTTP guard. Tool implementations still need their own authorization. Registration cannot attest to the code executed by a remote process.

## 3. Review policy and risk

Policy creation and YAML imports require `write:policy`, `admin` or `superadmin`. Keep demo registration disabled outside isolated demonstrations. Verify the tenant's latest active policy. Earlier overwritten versions are not automatically restored.

The activity window starts at the first authorized attempt and groups all tasks for one tenant and agent. Each attempt adds its configured points. An outbound attempt after a sensitive read adds 35 points to that decision. History alone reaching the block band stops approval resume. Independent tasks can interact, and requests can count even if a later policy refuses them. Pre-decision rejections are logged separately from the database decision chain.

## 4. Tune controls

Costs are estimated units per authorized attempt, including retries and approval resumes. Daily limits reset at UTC midnight. Minute limits and consecutive repeats reset each UTC minute. Redis retains counters for 48 hours after the last activity. Use persistent Redis with appropriate eviction settings. Losing state resets counters and nonce history.

After 20 completed active minutes the volume detector adds 30 points for a count more than three standard deviations above the prior mean, with a minimum deviation of one. This is an online statistical baseline. It needs representative traffic.

The optional text classifier uses word weights learned from labeled JSONL. Each row has `text` and a `label` of `review` or `benign`. Train only on curated de-identified data. Run `python -m scripts.train_review < training.jsonl > review.json`. Evaluate on separate data, keep the vocabulary private, and set `AGENTSHIELD_TEXT_MODEL` to an absolute file path before restarting the gateway. No production model or accuracy claim is supplied.

## 5. Verify audit history and tests

Use a separate `AGENTSHIELD_CHECKPOINT_KEY` of at least 32 random bytes. Run `python -m scripts.checkpoint write /protected/anchor-001.json` against a verified database. Retain each new file on independent write-protected storage. Verify the latest known anchor with `python -m scripts.checkpoint check /protected/anchor-001.json` before trusting a new one. Schedule these steps in your operations environment. Deletions after the most recent retained anchor may escape detection. The existing full-chain verifier treats sequence gaps as failures, including gaps caused by rolled-back inserts. Investigate gaps before establishing a new baseline.

Use disposable PostgreSQL and Redis instances for integration tests. The existing audit tests temporarily change database triggers. Set the development variables shown in the repository CI workflow and run the following from the backend directory.

```bash
python -m pip install -r requirements-dev.txt
alembic upgrade head
ruff check app tests
RUN_INTEGRATION_TESTS=1 python -m pytest -q
```

The benchmark report excludes request errors from valid decision denominators and latency. Review the error count alongside every rate. Historical benchmark files have not been regenerated. Benchmark callers need signing support before use with enforced profiles.

## Production readiness

- Use GET /api/v1/ready for traffic checks. Expect 200 and playground=postgresql after migration b3fc7d301e20. The existing /health endpoint remains a liveness check.
- The migration adds an expiring state table. Only the application database role should have access. Never expose the table to browser clients. Expired rows become inaccessible immediately and are removed in batches on subsequent writes. Backups may retain old values.
- Production rate limits and playground tests share PostgreSQL. Redis is still required for profiles configured through AGENTSHIELD_PROFILES. Signed requests must fail closed if that service is unavailable.
- A rollout from Redis can interrupt a pending playground test. Let tests finish before maintenance. The previous release can run with the new table present. Do not drop the table during rollback.
- Run tests/sandbox_smoke.py only against a disposable instance with synthetic data. Supply TEST_WORKSPACE_INVITE through the test process environment when invitation gating is enabled. Never use the production invite for CI.
- Before handling sensitive workloads, verify backup restoration in staging, configure external alerts for readiness failures, and measure latency and database connection use at the expected request rate.
