import { AgentManager } from "@/components/Workspaces";
import Enrollment from "@/components/Enrollment";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import {
  ShieldCheck,
  ShieldX,
  AlertTriangle,
  ChevronRight,
  Sparkles,
  Terminal,
  Shield,
} from "lucide-react";
import { Fragment, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowUpRight, Search, Clock3, Bot, ListFilter } from "lucide-react";
import "../dashboard.css";

import AuditStatusCard from "@/components/AuditStatusCard";
import LiveStream from "@/components/LiveStream";
import Traffic from "@/components/Traffic";
import VerdictBadge from "@/components/VerdictBadge";
import { api } from "@/lib/api";

export const Route = createFileRoute("/app/")({
  component: () => <Dashboard />,
});

type Decision = {
  agent_id: string;
  id: string;
  tool: string;
  verdict: string;
  risk_score: number;
  created_at: string;
  reasons: string[];
  arguments?: Record<string, unknown>;
  note?: string;
  policy_rule?: string;
  injection_score?: number;
  pii_labels?: string[];
  masked?: boolean;
};

type Approval = {
  agent_id: string;
  tool: string;
  id: string;
  decision_id: string;
  status: string;
};

type DecisionStats = {
  total: number;
  allow: number;
  escalate: number;
  block: number;
};

export function Dashboard({
  demo,
}: {
  demo?: { client: typeof api; id: string; panel: React.ReactNode };
}) {
  const client = demo?.client ?? api;
  const [expandedDecisionId, setExpandedDecisionId] = useState<string | null>(
    null,
  );

  // Live aggregate stats across all decisions (never drops or fluctuates with sliding windows)
  const {
    isError: statsError,
    isPending: loading,
    data: stats = { total: 0, allow: 0, escalate: 0, block: 0 },
  } = useQuery<DecisionStats>({
    queryKey: ["decisions-stats"],
    queryFn: async () => (await client.get("/decisions/stats")).data,
    refetchInterval: 3000,
    placeholderData: keepPreviousData,
  });

  // Recent decisions table
  const {
    dataUpdatedAt,
    isError: rowsError,
    isPending: rowsLoading,
    data: decisions = [],
  } = useQuery<Decision[]>({
    queryKey: ["decisions", "dashboard", 200],
    queryFn: async () => (await client.get("/decisions?limit=200")).data,
    refetchInterval: 3000,
    placeholderData: keepPreviousData,
  });

  const {
    isError: approvalError,
    isPending: queueLoading,
    data: approvals = [],
  } = useQuery<Approval[]>({
    queryKey: ["approvals-all"],
    queryFn: async () => (await client.get("/approvals?limit=500")).data,
    refetchInterval: 5000,
    placeholderData: keepPreviousData,
  });

  const counts = {
    pending: approvals.filter((a) => a.status === "pending").length,
  };

  const approvalByDecision: Record<string, Approval> = {};
  for (const a of approvals) approvalByDecision[a.decision_id] = a;

  const directory = useQuery<{ id: string; name: string }[]>({
    queryKey: ["agent-directory"],
    queryFn: async () =>
      demo
        ? [{ id: demo.id, name: "Mira" }]
        : (await client.get("/agents")).data,
    refetchInterval: 15000,
  });
  const agents = directory.data ?? [];
  const agentName = (id: string) =>
    agents.find((a) => a.id === id)?.name ?? id?.slice(0, 8) ?? "Unknown";
  const [tab, select] = useState("Overview");
  const [query, search] = useState("");
  const [filter, choose] = useState("");
  const [person, pick] = useState("");
  const filtered = decisions.filter(
    (d) =>
      (!person || person === d.agent_id) &&
      (!filter ||
        d.verdict === filter ||
        (filter === "HITL" && d.verdict === "ESCALATE")) &&
      [d.tool, d.id, d.policy_rule, agentName(d.agent_id)]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const stale = statsError || rowsError || approvalError || directory.isError;
  const tiles = [
    { label: "Total requests", value: stats.total, icon: Shield, key: "" },
    { label: "Allowed", value: stats.allow, icon: ShieldCheck, key: "ALLOW" },
    {
      label: "Escalated",
      value: stats.escalate,
      icon: AlertTriangle,
      key: "HITL",
    },
    { label: "Blocked", value: stats.block, icon: ShieldX, key: "BLOCK" },
  ];
  return (
    <div className="ops">
      <div className="dash-line hero-title">
        <div>
          <h2>{demo ? "Reviewer dashboard" : "Security overview"}</h2>
          <p className="muted">
            {stale
              ? "Some data is unavailable. Refresh to retry."
              : dataUpdatedAt
                ? "Updated " + new Date(dataUpdatedAt).toLocaleTimeString()
                : "Loading workspace…"}
          </p>
        </div>
        {demo ? (
          <a href="#review-desk" className="review-link">
            <Clock3 size={16} />
            Review queue <b>{counts.pending}</b>
          </a>
        ) : (
          <Link className="review-link" to="/app/approvals">
            <Clock3 size={16} /> Review queue{" "}
            <b>{approvalError || queueLoading ? "—" : counts.pending}</b>
            <ArrowUpRight size={15} />
          </Link>
        )}
      </div>
      {!demo && (
        <>
          {" "}
          <div className="ops-tabs">
            {["Overview", "Agents", "Audit & stream"].map((name) => (
              <button
                key={name}
                aria-pressed={tab === name}
                onClick={() => select(name)}
              >
                {name}
                {name === "Agents" && directory.data && (
                  <span>{agents.length}</span>
                )}
              </button>
            ))}
          </div>
          <div hidden={tab !== "Agents"}>
            <AgentManager />
            <Enrollment />
          </div>
          {tab === "Audit & stream" && (
            <div className="audit-grid">
              <AuditStatusCard />
              <LiveStream />
            </div>
          )}
        </>
      )}
      {tab === "Overview" && (
        <>
          <div className="ops-metrics">
            {tiles.map(({ label, value, icon: Icon, key }) => (
              <button
                className={"metric " + (key || "total")}
                key={label}
                aria-pressed={filter === key}
                onClick={() => {
                  choose(key);
                  pick("");
                  search("");
                  document
                    .getElementById("requests")
                    ?.scrollIntoView({ block: "start" });
                }}
              >
                <span>
                  <Icon size={17} />
                  {label}
                </span>
                <strong>
                  {loading || statsError ? "—" : value.toLocaleString()}
                </strong>
                <small>
                  {!key
                    ? "All time"
                    : stats.total && !statsError
                      ? ((value * 100) / stats.total).toFixed(1) +
                        "% of requests"
                      : "No data yet"}
                </small>
              </button>
            ))}
          </div>
          {demo?.panel}
          <div className="ops-middle">
            {rowsError || rowsLoading ? (
              <div className="panel">
                {rowsError ? "Activity unavailable" : "Loading activity…"}
              </div>
            ) : (
              <Traffic rows={decisions} updated={dataUpdatedAt} />
            )}
            <section className="panel agent-activity">
              <div className="dash-line">
                <h3>
                  <Bot size={18} />
                  Agent activity
                </h3>
                {demo ? (
                  <a href="#review-desk">Ask Mira ↗</a>
                ) : (
                  <button onClick={() => select("Agents")}>Manage ↗</button>
                )}
              </div>
              <p className="muted">
                Requests by agent · latest {decisions.length}
              </p>
              {directory.isError || rowsError ? (
                <p role="alert">Agent activity unavailable</p>
              ) : !decisions.length ? (
                <div className="agent-empty">
                  <Bot size={32} />
                  <strong>
                    {rowsLoading ? "Loading…" : "No agent calls yet"}
                  </strong>
                  {!demo && (
                    <button onClick={() => select("Agents")}>
                      Connect an agent →
                    </button>
                  )}
                </div>
              ) : (
                [...new Set(decisions.map((d) => d.agent_id))]
                  .map((id) => ({
                    id,
                    n: decisions.filter((d) => d.agent_id === id).length,
                  }))
                  .sort((a, b) => b.n - a.n)
                  .slice(0, 4)
                  .map(({ id, n }) => (
                    <button
                      key={id}
                      className="agent-line"
                      onClick={() => {
                        pick(id);
                        choose("");
                        search("");
                        document
                          .getElementById("requests")
                          ?.scrollIntoView({ block: "start" });
                      }}
                    >
                      <span>{agentName(id).slice(0, 2).toUpperCase()}</span>
                      <div>
                        <strong>{agentName(id)}</strong>
                        <div>
                          <i
                            style={{
                              width: (n / decisions.length) * 100 + "%",
                            }}
                          />
                        </div>
                      </div>
                      <b>{n}</b>
                    </button>
                  ))
              )}
            </section>
          </div>
          <div className="panel requests" id="requests">
            <div className="dash-line table-controls">
              <h3>
                <ListFilter size={17} />
                Recent decisions <span>{filtered.length}</span>
              </h3>
              <div className="filters-ops">
                <label>
                  <Search size={15} />
                  <input
                    type="search"
                    aria-label="Search decisions"
                    placeholder="Tool, agent, rule or ID"
                    value={query}
                    onChange={(e) => search(e.target.value)}
                  />
                </label>
                <select
                  aria-label="Filter by agent"
                  value={person}
                  onChange={(e) => pick(e.target.value)}
                >
                  <option value="">All agents</option>
                  {[
                    ...new Set([
                      ...agents.map((a) => a.id),
                      ...decisions.map((d) => d.agent_id),
                    ]),
                  ].map((id) => (
                    <option key={id} value={id}>
                      {agentName(id)}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter by verdict"
                  value={filter}
                  onChange={(e) => choose(e.target.value)}
                >
                  {tiles.map((t) => (
                    <option key={t.label} value={t.key}>
                      {t.key ? t.label : "All verdicts"}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-gray-400 border-b border-border text-xs uppercase tracking-wide">
                  <tr>
                    {/* Fix #11: expand chevron column */}
                    <th className="px-3 py-3 w-6" />
                    {/* Fix #10: date + time column */}
                    <th className="text-left px-5 py-3 font-medium">Time</th>
                    <th className="text-left px-5 py-3 font-medium">
                      Agent / tool
                    </th>
                    <th className="text-left px-5 py-3 font-medium">Verdict</th>
                    <th className="text-left px-5 py-3 font-medium">
                      Approval
                    </th>
                    <th className="text-right px-5 py-3 font-medium">Risk</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((d) => {
                    const ap = approvalByDecision[d.id];
                    const reasons = d.reasons ?? [];
                    const isExpanded = expandedDecisionId === d.id;
                    const colorClass =
                      d.verdict === "BLOCK"
                        ? "text-danger/70"
                        : d.verdict === "HITL" ||
                            (d.verdict as string) === "ESCALATE"
                          ? "text-warn/70"
                          : "text-gray-500";

                    return (
                      <Fragment key={d.id}>
                        {/* Fix #11: clickable row */}
                        <tr
                          onClick={() =>
                            setExpandedDecisionId(isExpanded ? null : d.id)
                          }
                          className="border-b border-border/40 hover:bg-panel-hover transition-colors cursor-pointer select-none"
                        >
                          <td className="pl-3 pr-1 py-3 align-top text-gray-500">
                            <button
                              aria-label={"Details for " + d.tool}
                              aria-expanded={isExpanded}
                            >
                              <ChevronRight
                                size={14}
                                className={`transition-transform duration-150 ${
                                  isExpanded ? "rotate-90" : ""
                                }`}
                              />
                            </button>
                          </td>
                          {/* Fix #10: date + time */}
                          <td className="px-5 py-3 text-gray-500 font-mono text-xs align-top whitespace-nowrap">
                            <div>
                              {new Date(d.created_at).toLocaleDateString([], {
                                month: "short",
                                day: "numeric",
                              })}
                            </div>
                            <div className="text-[11px]">
                              {new Date(d.created_at).toLocaleTimeString([], {
                                hour: "2-digit",
                                minute: "2-digit",
                                second: "2-digit",
                              })}
                            </div>
                          </td>
                          <td className="px-5 py-3 align-top">
                            <div className="agent-label">
                              {agentName(d.agent_id)}
                            </div>
                            <div className="font-mono text-xs font-semibold text-slate-200">
                              {d.tool}
                            </div>
                            {d.policy_rule ? (
                              <span className="inline-block text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400 border border-slate-700/50 mt-1">
                                {d.policy_rule}
                              </span>
                            ) : reasons.length > 0 ? (
                              <span className="text-[11px] text-slate-500 mt-0.5 block truncate max-w-[220px]">
                                {reasons[0]}
                              </span>
                            ) : null}
                          </td>
                          <td className="px-5 py-3 align-top">
                            <VerdictBadge verdict={d.verdict} />
                          </td>
                          <td className="px-5 py-3 align-top">
                            {ap ? (
                              <ApprovalBadge status={ap.status} />
                            ) : (
                              <span className="text-gray-700 text-xs">—</span>
                            )}
                          </td>
                          <td className="px-5 py-3 text-right text-xs text-gray-400 font-mono align-top">
                            {Math.round(d.risk_score)}
                          </td>
                        </tr>

                        {/* Expandable detail row: Groq reasoning, security signals, payload */}
                        {isExpanded &&
                          (() => {
                            const groqReasoning =
                              d.note ||
                              (d.arguments?._reasoning as string) ||
                              (d.arguments?.reasoning as string) ||
                              (d.arguments?.intent as string);

                            const cleanArgs = d.arguments
                              ? { ...d.arguments }
                              : null;
                            if (cleanArgs) {
                              delete cleanArgs._reasoning;
                              delete cleanArgs.reasoning;
                              delete cleanArgs.intent;
                            }
                            const hasCleanArgs =
                              cleanArgs && Object.keys(cleanArgs).length > 0;

                            return (
                              <tr
                                key={`${d.id}-detail`}
                                className="bg-slate-900/60 border-b border-border/60"
                              >
                                <td />
                                <td colSpan={5} className="px-5 py-4">
                                  <div className="space-y-3.5">
                                    {/* 1. Dedicated Reasons Summary Card */}
                                    <div
                                      className={`rounded-xl border p-4 space-y-3 ${
                                        d.verdict === "BLOCK"
                                          ? "bg-rose-950/20 border-rose-500/30 text-rose-200"
                                          : d.verdict === "HITL" ||
                                              (d.verdict as string) ===
                                                "ESCALATE"
                                            ? "bg-amber-950/20 border-amber-500/30 text-amber-200"
                                            : "bg-emerald-950/20 border-emerald-500/30 text-emerald-200"
                                      }`}
                                    >
                                      <div className="flex items-center justify-between flex-wrap gap-2">
                                        <div className="flex items-center gap-2 font-semibold text-sm text-white">
                                          {d.verdict === "BLOCK" ? (
                                            <ShieldX className="w-4 h-4 text-rose-400" />
                                          ) : d.verdict === "HITL" ||
                                            (d.verdict as string) ===
                                              "ESCALATE" ? (
                                            <AlertTriangle className="w-4 h-4 text-amber-400" />
                                          ) : (
                                            <ShieldCheck className="w-4 h-4 text-emerald-400" />
                                          )}
                                          <span>Reasons Summary</span>
                                        </div>
                                        <span
                                          className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                                            d.verdict === "BLOCK"
                                              ? "bg-rose-500/10 border-rose-500/30 text-rose-300"
                                              : d.verdict === "HITL" ||
                                                  (d.verdict as string) ===
                                                    "ESCALATE"
                                                ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
                                                : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                                          }`}
                                        >
                                          {d.verdict === "BLOCK"
                                            ? "Blocked by Policy"
                                            : d.verdict === "HITL" ||
                                                (d.verdict as string) ===
                                                  "ESCALATE"
                                              ? "Human Sign-off Required"
                                              : "Permitted by Policy"}
                                        </span>
                                      </div>

                                      {/* Plain-English synthesized explanation */}
                                      <div className="text-xs text-slate-200 leading-relaxed font-sans space-y-1.5">
                                        <p>
                                          {d.verdict === "BLOCK"
                                            ? `Operation on tool '${d.tool}' was refused by AgentShield security gateway. ${
                                                d.policy_rule
                                                  ? `Enforcing policy rule '${d.policy_rule}'.`
                                                  : ""
                                              } High-risk or prohibited operation detected.`
                                            : d.verdict === "HITL" ||
                                                (d.verdict as string) ===
                                                  "ESCALATE"
                                              ? `Operation on tool '${d.tool}' was escalated for Human-in-the-Loop review. ${
                                                  d.policy_rule
                                                    ? `Triggered security policy rule '${d.policy_rule}' due to sensitive resource access.`
                                                    : ""
                                                }`
                                              : `Operation on tool '${d.tool}' cleared all security checks within allowable safety parameters.`}
                                        </p>

                                        {/* Detailed decision triggers from the gateway */}
                                        {reasons.length > 0 && (
                                          <div className="pt-2 border-t border-slate-800/80">
                                            <span className="text-[10px] uppercase font-semibold tracking-wider text-slate-400 block mb-1.5">
                                              Policy & Gateway Decision
                                              Triggers:
                                            </span>
                                            <ul className="space-y-1 pl-1">
                                              {reasons.map((r, idx) => (
                                                <li
                                                  key={idx}
                                                  className="flex items-start gap-2 text-[11px] text-slate-300"
                                                >
                                                  <span
                                                    className={`w-1.5 h-1.5 rounded-full mt-1.5 flex-shrink-0 ${
                                                      d.verdict === "BLOCK"
                                                        ? "bg-rose-400"
                                                        : d.verdict ===
                                                              "HITL" ||
                                                            (d.verdict as string) ===
                                                              "ESCALATE"
                                                          ? "bg-amber-400"
                                                          : "bg-emerald-400"
                                                    }`}
                                                  />
                                                  <span>{r}</span>
                                                </li>
                                              ))}
                                            </ul>
                                          </div>
                                        )}
                                      </div>

                                      {/* Groq AI Reasoning & Intent Card if present */}
                                      {groqReasoning && (
                                        <div className="pt-2.5 border-t border-slate-800/80 flex items-start gap-2 text-xs">
                                          <Sparkles className="w-3.5 h-3.5 text-indigo-400 flex-shrink-0 mt-0.5" />
                                          <div>
                                            <span className="font-semibold text-indigo-300">
                                              AI Prompt Intent (Groq):{" "}
                                            </span>
                                            <span className="text-slate-300 font-sans">
                                              {groqReasoning}
                                            </span>
                                          </div>
                                        </div>
                                      )}
                                    </div>

                                    {/* 2. Security Signals & Policy Rule Badges */}
                                    <div className="flex flex-wrap items-center gap-2 text-xs">
                                      {d.policy_rule && (
                                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-800 text-slate-300 font-mono text-[11px] border border-slate-700">
                                          <Shield className="w-3 h-3 text-blue-400" />
                                          Rule: {d.policy_rule}
                                        </span>
                                      )}
                                      {d.injection_score !== undefined &&
                                        d.injection_score > 0 && (
                                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-500/10 text-rose-300 font-mono text-[11px] border border-rose-500/30">
                                            Injection Score:{" "}
                                            {Math.round(
                                              d.injection_score * 100,
                                            )}
                                            %
                                          </span>
                                        )}
                                      {d.pii_labels &&
                                        d.pii_labels.length > 0 && (
                                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-500/10 text-amber-300 font-mono text-[11px] border border-amber-500/30">
                                            PII Detected:{" "}
                                            {d.pii_labels.join(", ")}
                                          </span>
                                        )}
                                      {d.masked && (
                                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 text-[10px] border border-emerald-500/20">
                                          Masked
                                        </span>
                                      )}
                                    </div>

                                    {/* 3. Tool Call Arguments Payload */}
                                    {hasCleanArgs && (
                                      <div>
                                        <div className="flex items-center gap-1.5 text-slate-400 font-semibold uppercase tracking-wide text-[10px] mb-1.5">
                                          <Terminal className="w-3 h-3" />
                                          <span>Tool Arguments Payload</span>
                                        </div>
                                        <pre className="text-[11px] font-mono text-slate-300 bg-slate-950 border border-slate-800 rounded-lg p-2.5 overflow-x-auto whitespace-pre-wrap break-all">
                                          {JSON.stringify(cleanArgs, null, 2)}
                                        </pre>
                                      </div>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            );
                          })()}
                      </Fragment>
                    );
                  })}
                  {filtered.length === 0 && (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-5 py-12 text-center text-gray-500"
                      >
                        {rowsError
                          ? "Unable to load decisions"
                          : rowsLoading
                            ? "Loading decisions…"
                            : decisions.length
                              ? "No decisions match these filters."
                              : "Connect an agent and check a request to see it here."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function ApprovalBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    approved: "bg-success-soft text-success border-success/30",
    denied: "bg-danger-soft text-danger border-danger/30",
    pending: "bg-warn-soft text-warn border-warn/30",
    expired: "bg-panel text-gray-400 border-border",
  };
  const cls = map[status] || map.expired;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-semibold border ${cls}`}
    >
      {status}
    </span>
  );
}
