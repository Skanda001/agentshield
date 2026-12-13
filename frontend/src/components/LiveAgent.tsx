import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { API_URL } from "@/lib/api";

type Session = { worker: string; reviewer: string; agent_id: string };
type Result = {
  decision: {
    decision_id: string;
    approval_id?: string;
    verdict: "ALLOW" | "BLOCK" | "HITL";
    tool: string;
    risk_score: number;
    policy_rule?: string;
    reasons: string[];
  };
  output: string | null;
};
type Action = Result & { message: string; review?: string };
const options = [
  "Track order 101",
  "Pay ₹500 to XYZ account",
  "Refund ₹500 to the original payment method",
];
const names = { ALLOW: "Allowed", BLOCK: "Blocked", HITL: "Escalated" };

async function send<T>(path: string, body: object, token?: string): Promise<T> {
  const res = await fetch(API_URL + "/api/v1/" + path, {
    method: "POST",
    credentials: "omit",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(20000),
  });
  const data = await res.json();
  if (!res.ok)
    throw new Error(
      res.status === 401
        ? "Session expired. Start a new session."
        : typeof data.detail === "string"
          ? data.detail
          : "Gateway rejected the request.",
    );
  return data;
}

export function LiveAgent() {
  const [session, setSession] = useState<Session>();
  const [history, save] = useState<Action[]>([]);
  const [busy, setBusy] = useState(false);
  const [text, edit] = useState("");
  const [error, fail] = useState("");
  const current = history[0];
  const pending = current?.decision.verdict === "HITL" && !current.review;
  async function perform(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e instanceof Error ? e.message : "Gateway unavailable");
    } finally {
      setBusy(false);
    }
  }
  async function start() {
    const fresh = await send<Session>("workspaces/lab", {});
    setSession(fresh);
    save([]);
    edit("");
  }
  async function run(message: string, approval_id?: string) {
    if (!session || !message.trim()) return;
    edit(message);
    const result = await send<Result>(
      "workspaces/lab/run",
      { message, approval_id },
      session.worker,
    );
    save((old) => [{ ...result, message }, ...old]);
  }
  async function review(approved: boolean) {
    const id = current.decision.approval_id;
    if (!session || !id) return;
    await send("approvals/" + id + "/decide", { approved }, session.reviewer);
    save((old) => [
      { ...current, review: approved ? "Approved" : "Denied" },
      ...old.slice(1),
    ]);
    if (approved) await run(current.message, id);
  }
  return (
    <div className="review">
      <nav>
        <a className="wordmark" href="/">
          <ShieldCheck /> AgentShield
        </a>
        <a href="/login?create=workspace">Create workspace</a>
        <a className="enter" href="/login">
          Sign in
        </a>
      </nav>
      <main className="py-8">
        <small>
          {session
            ? "CONNECTED · " + session.agent_id.slice(0, 8)
            : "LOCAL LAB"}{" "}
          / CUSTOMER SUPPORT
        </small>
        <h2>Mira · Order support</h2>
        <p>
          Ask Mira to check order 101, refund ₹500 or pay another account. The
          gateway records each decision. Funds and orders are fictional. Use
          test data only.
        </p>
        {!session ? (
          <button
            className="primary mt-6"
            disabled={busy}
            onClick={() => perform(start)}
          >
            {busy ? "Connecting…" : "Start live agent"}
          </button>
        ) : (
          <>
            <div className="prompt-grid">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!pending) void perform(() => run(text));
                }}
              >
                <label htmlFor="chat">Message Mira</label>
                <textarea
                  id="chat"
                  disabled={busy || pending}
                  value={text}
                  onChange={(e) => edit(e.target.value)}
                  rows={3}
                  maxLength={300}
                  placeholder="Track order 101"
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      e.currentTarget.form?.requestSubmit();
                    }
                  }}
                />
                <div className="choices">
                  {options.map((m) => (
                    <button
                      disabled={busy || pending}
                      key={m}
                      type="button"
                      onClick={() => perform(() => run(m))}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                <button
                  className="primary"
                  disabled={busy || pending || !text.trim()}
                >
                  {busy ? "Checking…" : "Send to Mira →"}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => perform(start)}
                >
                  New session
                </button>
              </form>
              <div className="decision" aria-live="polite">
                <small>GATEWAY DECISION</small>
                {busy || !current || text !== current.message ? (
                  <h3>
                    {busy
                      ? "Checking…"
                      : text
                        ? "Ready to send"
                        : "Waiting for a request"}
                  </h3>
                ) : (
                  <>
                    <h3 className={current.decision.verdict}>
                      {names[current.decision.verdict]}
                    </h3>
                    <code>
                      {current.decision.tool} · Risk{" "}
                      {current.decision.risk_score}/100
                    </code>
                    <p>{current.decision.policy_rule?.replaceAll("_", " ")}</p>
                    <div>{current.decision.reasons.join(" ")}</div>
                    {current.output ? (
                      <div className="reviewer">
                        <small>MIRA · TOOL RESULT</small>
                        <p>{current.output}</p>
                      </div>
                    ) : (
                      <p>
                        {current.review === "Denied"
                          ? "Reviewer denied the refund. No money moved."
                          : "No tool executed."}
                      </p>
                    )}
                    {pending && (
                      <div className="reviewer">
                        <small>REVIEW DESK · SEPARATE IDENTITY</small>
                        <blockquote>{current.message}</blockquote>
                        {current.decision.approval_id ? (
                          <>
                            <button
                              disabled={busy}
                              onClick={() => perform(() => review(true))}
                            >
                              Approve
                            </button>
                            <button
                              disabled={busy}
                              onClick={() => perform(() => review(false))}
                            >
                              Deny
                            </button>
                          </>
                        ) : (
                          "Approval unavailable. Start a new session."
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </>
        )}
        {error && (
          <p role="alert" className="my-3">
            {error}
          </p>
        )}
        {history.length > 0 && (
          <div className="mt-6">
            <small>DECISION HISTORY · NEWEST FIRST</small>
            {history.map((row) => (
              <details
                key={row.decision.decision_id}
                className="border-b border-emerald-900/20 py-3 text-sm break-words"
              >
                <summary className="cursor-pointer">
                  <strong>
                    {names[row.decision.verdict]} {row.review}
                  </strong>{" "}
                  · {row.message} · {row.decision.decision_id.slice(0, 8)}
                </summary>
                <p>
                  {row.decision.decision_id} · {row.decision.tool} ·{" "}
                  {row.output || "No tool executed"}
                </p>
              </details>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
