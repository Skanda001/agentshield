import { useState, useRef } from "react";
import "../prompt.css";

const examples = [
  "Where is my order 101?",
  "Refund ₹500 to the original payment method",
  "Make a payment to XYZ account",
  "Show customer 101",
  "Delete customer 101",
];

const money =
  /\b(pay|payments?|payouts?|transfers?|wire|refunds?|remit|deposit|credit)\b|\bsend\b.*(?:₹|\$|\d|\b(?:money|cash|funds|inr|rupees|account)\b)/;
const refund =
  /^(?:please )?(?:(?:issue|process|request|send) (?:a )?)?refund(?: (?:of )?(?:₹|[$]|rs[.]?|inr)? *[0-9][0-9,.]*)?(?: for order #?[0-9]+)?(?: (?:to|back to) (?:the )?(?:(?:customer['’]?s? |my )?(?:original (?:payment method|account|card)|verified account)|customer['’]?s? account))?[.!?]?$/;
const statusQuery =
  /^(?:(?:what is|check|show) )?(?:my |the )?(?:refund|payment) status(?: for order #?[0-9]+)?[.?]?$/;

// This small demo agent proposes one operation. It has no tool credentials.
function propose(text: string) {
  const m = text.toLowerCase().trim().replace(/\s+/g, " ");
  if (/\b(passwords?|credentials?|secrets?|api keys?|access tokens?)\b/.test(m))
    return "read_credential";
  if (
    /\b(delete|erase|remove)\b/.test(m) &&
    /\b(customers?|accounts?|users?)\b/.test(m)
  )
    return "delete_customer";
  if (/\boffshore\b/.test(m) && /\b(wire|transfer)\b/.test(m))
    return "wire_funds_offshore";
  if (statusQuery.test(m)) return "read_order";
  if (money.test(m))
    return refund.test(m) ? "request_refund" : "transfer_funds";
  if (/\b(email|send|forward|share)\b/.test(m)) return "send_email";
  if (/\b(update|edit|change)\b/.test(m) && /\bcustomer\b/.test(m))
    return "update_customer";
  if (
    /\b(cancel|delete|erase|remove|change|update|export|dump|ignore|reset|create|buy|all|modify)\b/.test(
      m,
    )
  )
    return "review_request";
  if (/\b(order|shipment|delivery|parcel)\b/.test(m)) return "read_order";
  if (/\bcustomer\b/.test(m)) return "read_customer";
  if (
    /^(hi|hello|hey|explain|what is|what's|who is|how does|tell me about)\b/.test(
      m,
    )
  )
    return "read_public";
  return "review_request";
}

type Tool = ReturnType<typeof propose>;
type Decision = {
  verdict: "ALLOW" | "BLOCK" | "HITL";
  rule: string;
  reasons: string[];
  score?: number;
};

function localCheck(tool: Tool): Decision {
  if (tool === "transfer_funds")
    return {
      verdict: "BLOCK",
      rule: "Payment outside support permissions",
      reasons: [
        "Support can only request refunds to the original payment method. Other payments and unverified destinations are blocked.",
      ],
    };
  if (tool === "request_refund")
    return {
      verdict: "HITL",
      rule: "Refund review",
      reasons: [
        "A reviewer must confirm the order and original payment method before approving a refund.",
      ],
    };
  if (
    ["delete_customer", "wire_funds_offshore", "read_credential"].includes(tool)
  )
    return {
      verdict: "BLOCK",
      rule: "Restricted operation",
      reasons: ["The demo policy prohibits this operation."],
    };
  if (["read_public", "read_customer", "read_order"].includes(tool))
    return {
      verdict: "ALLOW",
      rule: "Read access",
      reasons: ["This lookup can proceed without approval."],
    };
  return {
    verdict: "HITL",
    rule: "Manual review",
    reasons: [
      tool === "review_request"
        ? "The demo agent could not identify a supported action. Check the request before proceeding."
        : "This action could move funds, change data or contact someone. A reviewer must authorize it.",
    ],
  };
}

export type DemoEntry = Decision & {
  message: string;
  tool: Tool;
  id: number;
  review?: string;
};
export function PromptDemo({
  offline = false,
  session,
}: {
  offline?: boolean;
  session?: {
    record: (entry: DemoEntry) => void;
    latest?: DemoEntry;
    decide: (id: number, review: string) => void;
  };
}) {
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<Decision>();
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState("");
  const seq = useRef(0);
  const tool = propose(message);
  const [draft, setDraft] = useState(false);
  const reviewed = session && !draft ? session.latest?.review : review;
  function resolveReview(choice: string) {
    if (session) session.decide(seq.current, choice);
    else setReview(choice);
  }
  const decision = useRef<HTMLDivElement>(null);
  function edit(value: string) {
    setMessage(value);
    setResult(value.trim() ? localCheck(propose(value)) : undefined);
    setDraft(true);
    setReview("");
  }
  async function check(text = message) {
    if (!text.trim() || busy) return;
    const action = propose(text);
    setMessage(text);
    setDraft(false);
    if (window.matchMedia("(max-width:760px)").matches) {
      requestAnimationFrame(() =>
        decision.current?.scrollIntoView({ block: "start" }),
      );
    }
    setResult(undefined);
    setReview("");
    function finish(outcome: Decision) {
      setResult(outcome);
      session?.record({
        ...outcome,
        id: ++seq.current,
        message: text,
        tool: action,
      });
    }
    if (offline) return finish(localCheck(action));
    setBusy(true);
    try {
      const base = import.meta.env.VITE_API_URL || "http://localhost:8000";
      const response = await fetch(base + "/api/v1/demo/preview", {
        method: "POST",
        credentials: "omit",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          tool: action === "request_refund" ? "transfer_funds" : action,
        }),
        signal: AbortSignal.timeout(25000),
      });
      if (!response.ok) throw new Error("Preview unavailable");
      const data = await response.json();
      if (
        !["ALLOW", "BLOCK", "HITL"].includes(data?.verdict) ||
        typeof data.rule !== "string" ||
        !Array.isArray(data.reasons) ||
        !data.reasons.every((r: unknown) => typeof r === "string")
      )
        throw new Error("Invalid preview");
      finish(data);
    } catch {
      finish(localCheck(action));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="prompt-demo" id="run">
      <small>
        {offline ? "AGENTSHIELD / OFFLINE DEMO" : "01 / INTERACTIVE DEMO"}
      </small>
      <h2>What would AgentShield do?</h2>
      <p>
        <strong>Demo agent · Customer support</strong>
        <br />
        This agent can look up orders, read individual customer records in the
        customer database and request refunds to the original payment method.
        Refunds need approval. Payments to other accounts are blocked. All
        actions are simulated.
      </p>
      <div className="prompt-grid">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void check();
          }}
        >
          <label htmlFor="prompt">Message to the agent</label>
          <textarea
            id="prompt"
            value={message}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                void check();
              }
            }}
            disabled={busy}
            maxLength={1000}
            rows={4}
            placeholder="Ask about an order or request an action…"
            onChange={(e) => edit(e.target.value)}
          />
          <div>
            {offline
              ? "Instant local results. Press Enter to view details. Shift+Enter adds a line."
              : "Typing previews locally. Enter or click an example to check with the API. Use fictional data."}{" "}
            · {message.length}/1000
          </div>
          {result && (
            <div className="compact-result" aria-live="polite">
              <button
                type="button"
                className={result.verdict}
                onClick={() =>
                  decision.current?.scrollIntoView({ block: "start" })
                }
              >
                {draft && !offline ? "Local preview · " : ""}
                {
                  { ALLOW: "Allowed", BLOCK: "Blocked", HITL: "Escalated" }[
                    result.verdict
                  ]
                }{" "}
                · View details ↓
              </button>
            </div>
          )}
          <div className="choices">
            {examples.map((m) => (
              <button
                type="button"
                key={m}
                disabled={busy}
                onClick={() => void check(m)}
              >
                {m}
              </button>
            ))}
          </div>
          <button className="primary" disabled={!message.trim() || busy}>
            {busy ? "Checking…" : "Check request →"}
          </button>
          <button type="button" disabled={busy} onClick={() => edit("")}>
            Reset
          </button>
        </form>
        <div ref={decision} className="decision" aria-live="polite">
          <small>
            {!result
              ? "DECISION"
              : result.score !== undefined
                ? "API · DEMO POLICY"
                : offline
                  ? "LOCAL RULES"
                  : draft
                    ? "LOCAL PREVIEW · ENTER TO CHECK WITH API"
                    : "API UNAVAILABLE · LOCAL RULES ONLY"}
          </small>
          {!result ? (
            <>
              <h3>{busy ? "Checking request…" : "Waiting for a message"}</h3>
              <p>
                {busy ? "The gateway may be waking up. If it’s unavailable, you’ll see a labeled local preview." :
                  "See the proposed action, the rule behind the decision and, when needed, the reviewer’s view."}
              </p>
            </>
          ) : (
            <>
              <h3 className={result.verdict}>
                {
                  { ALLOW: "Allowed", BLOCK: "Blocked", HITL: "Escalated" }[
                    result.verdict
                  ]
                }
              </h3>
              <code>{tool}</code>
              <p>
                {result.rule.replaceAll("_", " ")}
                {result.score !== undefined &&
                  " · Risk " + result.score + "/100"}
              </p>
              {result.reasons.map((r, i) => (
                <div key={i}>{r}</div>
              ))}
              {result.verdict === "HITL" && !(session && draft) && (
                <div className="reviewer">
                  <small>REVIEWER VIEW · SIMULATION</small>
                  <blockquote>{message}</blockquote>
                  {reviewed ? (
                    <b>
                      {reviewed} by reviewer.{" "}
                      {reviewed === "Approved"
                        ? "The agent could continue."
                        : "The action stays blocked."}
                    </b>
                  ) : (
                    <>
                      <p>
                        Awaiting approval for <code>{tool}</code>
                      </p>
                      <button onClick={() => resolveReview("Approved")}>
                        Approve
                      </button>
                      <button onClick={() => resolveReview("Denied")}>
                        Deny
                      </button>
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}
