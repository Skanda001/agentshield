# AgentShield — Known Limitations

> This document is honest about what AgentShield does **not** do or does **partially**.
> Every item here is a known gap — not a bug that will be silently fixed.

---

See the [rollout guide](../ROLLOUT.md) for configuration, tests and remaining deployment steps.

## Detection gaps

1. Tool identity. Enrolled callers use server-managed tool profiles. Legacy callers still rely on tool-name heuristics. A registered name cannot prove that an external tool implements the declared behavior.
2. Language coverage. Selected multilingual phrases and optional learned weights complement the existing patterns. No general multilingual accuracy has been established.
3. Activity. Enrolled HTTP callers share a fixed window per agent. This can group unrelated workflows, and operations outside the gateway remain invisible.

## Security trade-offs

### 4. JWT in localStorage

The frontend stores JWT access tokens in `localStorage`. This is vulnerable to XSS — any injected script can read and exfiltrate the token.

**Mitigations in place**: No `dangerouslySetInnerHTML`; all user-supplied content sanitised before render; strict Content-Security-Policy header recommended.

**Full fix**: Move to `httpOnly` `SameSite=Strict` cookie. This requires CSRF protection on the backend and is deferred because it adds complexity for the cross-origin Vercel → Render architecture.

### 5. Redis outages

IP rate limits fall back to bounded per-process counters. Enrolled requests require Redis for shared nonce and activity state and fail closed on outages.

### 6. Audit checkpoints

The checkpoint command signs a global chain anchor. Detection of missing history depends on keeping and checking an independent, recent anchor. External scheduling and storage are operator responsibilities.

---

## Infrastructure Gaps

### 7. Supabase RLS restricted ✅

`supabase_schema.sql` and `supabase_logger.py` restrict RLS policies to `service_role` only (`FOR ALL TO service_role`). Anonymous read and insert are disabled. All Supabase proxy endpoints in `/api/v1/supabase` require agent JWT authentication with tenant scoping, and configuration updates require the `admin` scope. Outbound payloads to Groq and Supabase are stripped of raw tool arguments and PII is masked in-flight. Tests are in `tests/test_supabase_pii_flow.py`.

### 8. SDK fail-closed verified ✅

The `shield/decorator.py` `@protect` decorator defaults to `fail_closed=True`. When the gateway is unreachable, times out, or returns a non-200 status, `ShieldError` is raised and the wrapped function does **NOT** execute. The fail-open path (`fail_closed=False`) is an explicit opt-in. Tests are in `tests/test_sdk_decorator.py`.

### 9. CI pipeline added ✅

`.github/workflows/ci.yml` runs ruff, alembic check, pytest (unit + integration with real Postgres/Redis), and frontend typecheck + build on every push and PR.

---

## Benchmark Honesty

The current benchmark (`benchmark_results.json`) reports:
- `protection_rate: 0.0` for the benign category — this is correct (benign requests should not be blocked), but the metric name is misleading. It should be `false_positive_rate`.
- HITL is counted as "protected" — which overstates blocking capability.
- p95 latency ~11.8s — caused by synchronous Groq LLM call in the decision path. The LLM explanation has since been moved to a background task.

The stated benchmark numbers in the README reflect the state **before** these fixes.
