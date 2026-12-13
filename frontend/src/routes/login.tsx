import {Signup} from "@/components/Workspaces";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { Shield, ArrowLeft } from "lucide-react";
import { useAuth } from "@/lib/auth";

export const Route = createFileRoute("/login")({
  component: Access,
});

function Access(){return Route.useSearch({select:s=>(s as {create?:string}).create})==="workspace"?<Signup/>:<Login/>}
function Login() {
  const [apiKey, setApiKey] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(apiKey.trim());
      navigate({ to: "/app" });
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Invalid API key");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="sign-in min-h-screen flex items-center justify-center bg-bg relative">
      <div className="fixed inset-0 pointer-events-none">
        <div className="absolute top-1/3 left-1/2 -translate-x-1/2 w-[600px] h-[600px] rounded-full bg-accent/5 blur-[120px]" />
      </div>

      <div className="relative z-10 w-full max-w-md px-6">
        <Link
          to="/"
          className="inline-flex items-center gap-2 text-sm text-gray-400 hover:text-white mb-8 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to home
        </Link>

        <div className="card p-8 animate-slide-up">
          <div className="flex items-center gap-2 mb-6">
            <Shield className="w-6 h-6 text-accent" />
            <span className="font-bold text-lg">AgentShield</span>
          </div>

          <h1 className="text-2xl font-bold mb-2">Sign in</h1>
          <p className="text-gray-400 text-sm mb-6">
            Paste your API key to continue.
          </p>

          <form onSubmit={submit}>
            <label className="block text-sm text-gray-300 mb-2">API Key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="ash_..."
              className="w-full px-3 py-2.5 bg-bg border border-border rounded-lg mb-4 font-mono text-sm focus:border-accent focus:outline-none transition-colors"
              autoFocus
            />

            {error && (
              <div className="text-danger text-sm mb-4 px-3 py-2 rounded-lg bg-danger-soft">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !apiKey.trim()}
              className="btn-primary w-full py-2.5"
            >
              {loading ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <a className="block text-center text-sm mt-5 text-emerald-300" href="/#run">Try a prompt</a>
          <div className="mt-4 pt-4 border-t border-border">
            <p className="text-xs text-gray-500 text-center mb-3">
              Don't have an API key?
              <a className="block mt-3 text-emerald-300" href="/login?create=workspace">Create workspace</a>
            </p>
            <a href="/?demo=dashboard" className="btn-ghost w-full py-2.5 text-sm flex justify-center">
              {import.meta.env.DEV || import.meta.env.VITE_LIVE_AGENT_LAB==="true" ? "Live agent demo" : "Open sample dashboard"}
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}