import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { PromptDemo, type DemoEntry } from "./PromptDemo";

const labels = { ALLOW: "Allowed", BLOCK: "Blocked", HITL: "Escalated" };
const pending = (row: DemoEntry) => row.verdict === "HITL" && !row.review;

export function SampleDashboard() {
  const [rows, setRows] = useState<DemoEntry[]>([]);
  const [queue, setQueue] = useState(false);
  const [version, reset] = useState(0);
  function decide(id: number, review: string) {
    setRows((old) =>
      old.map((row) =>
        row.id === id && pending(row) ? { ...row, review } : row,
      ),
    );
  }
  const shown = queue ? rows.filter(pending) : rows;
  return (
    <div className="review">
      <nav>
        <a href="/" className="wordmark">
          <ShieldCheck size={28} /> AgentShield
        </a>
        <a href="#activity">Activity</a>
        <a href="/login" className="enter">
          Sign in
        </a>
      </nav>
      <main>
        <div className="pt-8">
          <small>DEMO / CUSTOMER SUPPORT</small>
          <h2>Sample dashboard</h2>
          <p>
            Submit a request below to see it here. Reviews are simulated.
            Refreshing clears this session.
          </p>
          <div className="scores" aria-live="polite">
            <div>
              Requests<b>{rows.length}</b>
            </div>
            <div>
              Allowed<b>{rows.filter((r) => r.verdict === "ALLOW").length}</b>
            </div>
            <div>
              Blocked<b>{rows.filter((r) => r.verdict === "BLOCK").length}</b>
            </div>
            <div>
              Escalated<b>{rows.filter((r) => r.verdict === "HITL").length}</b>
            </div>
          </div>
        </div>
        <div
          id="activity"
          className="rounded-2xl border border-emerald-900/20 bg-white p-5"
        >
          <div className="flex flex-wrap items-center gap-4 text-sm font-semibold">
            <button
              className={queue ? "" : "underline"}
              aria-pressed={!queue}
              onClick={() => setQueue(false)}
            >
              All activity
            </button>
            <button
              className={queue ? "underline" : ""}
              aria-pressed={queue}
              onClick={() => setQueue(true)}
            >
              Pending reviews ({rows.filter(pending).length})
            </button>
            <button
              disabled={!rows.length}
              className="ml-auto disabled:opacity-40"
              onClick={() => {
                reset((v) => v + 1);
                setRows([]);
                setQueue(false);
              }}
            >
              Clear session
            </button>
          </div>
          <div className="max-h-64 overflow-auto mt-4">
            {!shown.length && (
              <div className="text-sm">
                {queue
                  ? "No pending reviews."
                  : "No requests yet. Try an order lookup or a refund."}
              </div>
            )}
            {shown.map((row) => (
              <details
                key={row.id}
                className="border-t border-emerald-900/10 py-3 text-sm"
              >
                <summary className="cursor-pointer break-words">
                  <strong>
                    {labels[row.verdict]} {row.review && "· " + row.review}
                  </strong>{" "}
                  — {row.message}
                </summary>
                <div className="pt-3 break-words">
                  {row.tool} · {row.rule.replaceAll("_", " ")} ·{" "}
                  {row.score === undefined
                    ? "Local rules"
                    : "API risk " + row.score + "/100"}
                </div>
                <div>{row.reasons.join(". ")}</div>
                {pending(row) && (
                  <div className="mt-3 flex gap-4">
                    <button
                      className="primary"
                      onClick={() => decide(row.id, "Approved")}
                    >
                      Approve request
                    </button>
                    <button onClick={() => decide(row.id, "Denied")}>
                      Deny request
                    </button>
                  </div>
                )}
              </details>
            ))}
          </div>
        </div>
        <PromptDemo
          key={version}
          session={{
            record: (entry) => setRows((old) => [entry, ...old]),
            latest: rows[0],
            decide,
          }}
        />
      </main>
    </div>
  );
}
