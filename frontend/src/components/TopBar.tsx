import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useRouterState } from "@tanstack/react-router";
import { RefreshCw, Lock } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const PAGE_TITLES: Record<string, string> = {
  "/app": "Dashboard",
  "/app/approvals": "Approvals",
  "/app/policies": "Policies",
  "/app/audit": "Audit & Compliance Desk",
  "/app/kill-switch": "Kill Switch",
};

/** URL-safe Base64 decode (handles Base64URL chars - and _, missing padding) */
function b64UrlDecode(str: string): string {
  let base64 = str.replace(/-/g, "+").replace(/_/g, "/");
  const pad = base64.length % 4;
  if (pad) base64 += "=".repeat(4 - pad);
  return atob(base64);
}

/** Decode JWT payload safely, return null on failure */
function decodeJwt(token: string): Record<string, unknown> | null {
  try {
    return JSON.parse(b64UrlDecode(token.split(".")[1]));
  } catch {
    return null;
  }
}

export default function TopBar() {
  const qc = useQueryClient();
  const { logout } = useAuth();
  const { location } = useRouterState();
  const path = location.pathname;
  const title = PAGE_TITLES[path] || "AgentShield";

  const {data: audit, isError}=useQuery<{valid:boolean}>({
    queryKey:["audit-verify"],queryFn:async()=>(await api.get("/audit/verify")).data,
    refetchInterval:30000
  })
  const auditValid=isError?undefined:audit?.valid

  // Fix #17: derive user display name from JWT
  const token = localStorage.getItem("token");
  const payload = token ? decodeJwt(token) : null;
  const agentLabel =
    (payload?.agent_name as string) ||
    (payload?.sub as string)?.slice(0, 12) ||
    null;

  return (
    <header className="h-14 flex-shrink-0 border-b border-slate-800 bg-[#0B0F17] flex items-center justify-between px-6 z-10">
      {/* Title */}
      <div className="flex items-center gap-2 text-xs">
        <span className="text-slate-400 font-medium">AgentShield</span>
        <span className="text-slate-600">/</span>
        <h1 className="font-semibold text-white">{title}</h1>
      </div>

      {/* Right Actions */}
      <div className="flex items-center gap-2.5">
        <Link to="/app/audit" className="hidden sm:flex items-center gap-2 text-xs">
          <Lock size={14}/>{auditValid===true?"Audit verified":auditValid===false?"Audit mismatch":"Audit unverified"}
        </Link>
        <a href="/#run" className="btn-ghost">Try a prompt</a>

        {/* Global Refresh */}
        <button
          onClick={() => qc.invalidateQueries()}
          className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          title="Refresh all data"
        >
          <RefreshCw className="w-3.5 h-3.5" />
        </button>

        {/* Fix #17: User avatar with agent name */}
        <div className="flex items-center gap-2">
          {agentLabel && (
            <span className="hidden sm:block text-[11px] text-slate-400 font-mono max-w-[96px] truncate" title={String(payload?.sub ?? "")}>
              {agentLabel}
            </span>
          )}
          <button
            onClick={logout}
            title="Log out"
            className="w-7 h-7 rounded-md bg-blue-600 flex items-center justify-center text-xs font-semibold text-white hover:bg-blue-700 transition-colors"
          >
            AS
          </button>
        </div>
      </div>
    </header>
  );
}