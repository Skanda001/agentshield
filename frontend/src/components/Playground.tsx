import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, API_URL } from "@/lib/api";

type Run = {
  id: string;
  message: string;
  stage: string;
  sandbox: boolean;
  reply?: string;
  output?: string;
  awaiting_review?: boolean;
  resume_verdict?: string;
  review?: string;
  tool?: string;
  reason?: string;
  arguments?: object;
  decision?: {
    tool: string;
    verdict: string;
    approval_id?: string;
    risk_score: number;
    policy_rule?: string;
    reasons: string[];
    decision_id: string;
  };
};
export function Playground({
  agent,
}: {
  agent: { name: string; id: string; scopes: string[] };
}) {
  const [sandbox, setSandbox] = useState(false);
  const [mode, setMode] = useState("Sample");
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [started, setStarted] = useState("");
  const cache = useQueryClient();
  const path = "/workspaces/agents/" + agent.id + "/play";
  const state = useQuery<{ online: boolean; run: Run | null }>({
    queryKey: ["playground", agent.id],
    queryFn: async () => (await api.get(path)).data,
    refetchInterval: 2000,
    retry: false,
    gcTime: 0,
  });
  const run = state.data?.run;
  const d = run?.decision;
  const review =
    run?.review === "denied"
      ? "Rejected"
      : run?.review === "approved" || run?.review === "used"
        ? "Approved"
        : run?.review === "pending"
          ? ""
          : run?.review;

  const online = state.data?.online && !state.isError;
  const waiting = run?.stage === "Waiting for agent";
  const reviewing =
    run?.awaiting_review &&
    ["pending", "approved", "used"].includes(run.review || "");
  async function submit(approved?: boolean) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (approved === undefined) {
        const { data } = await api.post(path, { message: prompt, sandbox });
        setStarted(data.id);
      } else {
        await api.post("/approvals/" + d?.approval_id + "/decide", {
          approved,
        });
      }
      await state.refetch();
      await cache.invalidateQueries({ type: "active" });
    } catch (e: any) {
      const detail = e.response?.data?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : "Could not complete the request. Check the connection or review queue.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="rounded-xl border border-slate-700 p-4 space-y-4 bg-slate-950/40 text-sm">
      <div className="flex flex-wrap gap-3 justify-between">
        <h3 className="text-lg font-semibold">{agent.name} · Playground</h3>
        <span className={online ? "text-emerald-300" : "text-amber-300"}>
          {state.isError
            ? "Gateway unavailable"
            : online
              ? "● Connector online"
              : state.isLoading
                ? "Checking…"
                : "○ Waiting for connector"}
        </span>
      </div>
      <details open={!online}>
        <summary className="cursor-pointer">Attach a Python agent</summary>
        <ol className="list-decimal ml-5 space-y-2 my-3">
          <li>
            <a
              className="underline text-emerald-300"
              href="/connect_agent.py"
              download
            >
              Download the connector
            </a>{" "}
            and open it on your machine. Python 3.10+ is required.
          </li>
          <li>
            Use the built-in order planner or replace <code>plan(message)</code>{" "}
            with your agent’s planning function. Return a tool and arguments
            without running the tool.
          </li>
          <li>
            Run this in the download folder and enter this agent’s key when
            prompted. Keep the terminal open.
          </li>
        </ol>
        <div className="flex flex-wrap gap-2 my-3">
          {["Sample", "AI chat", "LangChain", "CrewAI", "MCP"].map((m) => (
            <button
              key={m}
              className={mode === m ? "btn-primary" : "btn-ghost"}
              onClick={() => setMode(m)}
            >
              {m}
            </button>
          ))}
        </div>
        {mode === "AI chat" && (
          <p>
            Install langchain-groq. Set GROQ_API_KEY and GROQ_MODEL locally.
            Groq receives your prompts and up to four previous turns. Restart to
            clear memory.
          </p>
        )}
        {mode === "MCP" && (
          <p>
            <a className="underline" href="/planner_server.py" download>
              Download sample planner_server.py
            </a>{" "}
            beside the connector. Install mcp and use a trusted Python stdio
            server with a plan_action tool that returns JSON.
          </p>
        )}
        {["LangChain", "CrewAI"].includes(mode) ? (
          <>
            <p>
              Import your planning-only{" "}
              {mode === "CrewAI"
                ? "crew with no tools or delegation"
                : "model or Runnable"}{" "}
              in a script beside the connector. Return one proposal per prompt.
            </p>
            <pre className="overflow-auto bg-black/40 p-3 rounded-lg">{`from connect_agent import serve, ${mode.toLowerCase()}
from my_agent import planner
serve("${API_URL}", ${mode.toLowerCase()}(planner))`}</pre>
          </>
        ) : (
          <pre className="overflow-auto bg-black/40 p-3 rounded-lg">
            python connect_agent.py "{API_URL}"
            {mode === "AI chat"
              ? " --chat"
              : mode === "MCP"
                ? " --mcp planner_server.py"
                : ""}
          </pre>
        )}
      </details>
      <p className="text-slate-400">
        Use sample data only. Prompts go to your connector. Decisions and
        approvals enter your workspace history. AgentShield runs no external
        tools here.
      </p>
      <div className="flex flex-wrap gap-2">
        {["Track order 101", "Refund ₹500", "Pay ₹500 to XYZ account"].map(
          (s) => (
            <button key={s} className="btn-ghost" onClick={() => setPrompt(s)}>
              {s}
            </button>
          ),
        )}
      </div>
      <label className="flex items-start gap-3 rounded-lg border border-slate-700 p-3">
        <input
          type="checkbox"
          checked={sandbox}
          onChange={(e) => setSandbox(e.target.checked)}
        />
        <span>
          Run sandbox tools
          <div className="text-xs text-slate-400">
            Read fictional order 101 or refund ₹500 to its original card after
            approval. All other tools stay in dry run. Keep the connector online
            through review.
          </div>
        </span>
      </label>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <textarea
          aria-label="Test prompt"
          className="input w-full min-h-20"
          placeholder="Ask your agent to do something…"
          value={prompt}
          maxLength={1000}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <button
          className="btn-primary"
          disabled={!online || busy || waiting || reviewing || !prompt.trim()}
        >
          {waiting
            ? "Waiting for proposal…"
            : reviewing
              ? "Review in progress"
              : "Run test"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-red-300">
          {error}
        </p>
      )}
      <div aria-live="polite">
        {run ? (
          <div className="rounded-xl bg-slate-950 p-4 space-y-2 break-words">
            <p className="text-slate-400">Latest test · {run.message}</p>
            {run.reply && <p>Planner · {run.reply}</p>}
            {d ? (
              <>
                <strong
                  className={
                    d.verdict === "ALLOW"
                      ? "text-emerald-300"
                      : d.verdict === "BLOCK"
                        ? "text-red-300"
                        : "text-amber-300"
                  }
                >
                  {d.verdict === "HITL" ? "ESCALATED" : d.verdict} · {d.tool} ·
                  Risk {d.risk_score}/100
                </strong>
                <pre className="overflow-auto text-xs">
                  {JSON.stringify(run.arguments, null, 2)}
                </pre>
                <p>
                  {d.policy_rule} {d.reasons.join(" ")}
                </p>
                {d.approval_id &&
                  d.verdict === "HITL" &&
                  (review ? (
                    <p>{review} · Review recorded</p>
                  ) : (
                    <div className="flex gap-3">
                      <button
                        disabled={busy}
                        className="btn-primary"
                        onClick={() => submit(true)}
                      >
                        Approve test
                      </button>
                      <button
                        disabled={busy}
                        className="btn-ghost"
                        onClick={() => submit(false)}
                      >
                        Reject test
                      </button>
                    </div>
                  ))}
                {run.resume_verdict && (
                  <p>After review · {run.resume_verdict}</p>
                )}
                {run.output && (
                  <p className="rounded-lg bg-emerald-950 text-emerald-200 p-3">
                    {run.output}
                  </p>
                )}
                <p className="text-xs text-slate-400">
                  {run.sandbox ? "Sandbox" : "Dry run"} ·{" "}
                  {run.output
                    ? "Executed"
                    : run.awaiting_review && run.review === "approved"
                      ? "Waiting for connector"
                      : "No tool executed"}{" "}
                  · {d.decision_id}
                </p>
              </>
            ) : (
              <p>
                {run.stage} {run.tool} {run.reason}
              </p>
            )}
          </div>
        ) : (
          started &&
          !state.isError && (
            <p>Test expired. Check the connector and try again.</p>
          )
        )}
      </div>
    </div>
  );
}
