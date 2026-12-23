import { Playground } from "./Playground";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, API_URL } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Identity = {
  id: string;
  name: string;
  role: string;
  scopes: string[];
  status: string;
};
type Issued = { api_key: string; agent: Identity };
function problem(e: any) {
  const detail = e.response?.data?.detail;
  return typeof detail === "string"
    ? detail
    : (detail?.[0]?.msg ??
        "Unable to complete this request. Check the gateway connection.");
}
function KeyCard({ item }: { item: Issued }) {
  const [show, setShow] = useState(false);
  const [copy, setCopy] = useState("Copy key");
  return (
    <div className="my-4 space-y-3 rounded-xl bg-slate-950 p-4 text-sm">
      <b>{item.agent.name} · Save this key now</b>
      <p>It is shown once. Store it in a secret manager.</p>
      <input
        className="input w-full"
        aria-label="Issued key"
        readOnly
        type={show ? "text" : "password"}
        value={item.api_key}
      />
      <button
        className="btn-ghost"
        type="button"
        onClick={() => setShow(!show)}
      >
        {show ? "Hide" : "Reveal"}
      </button>
      <button
        className="btn-ghost"
        type="button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(item.api_key);
            setCopy("Copied");
          } catch {
            setCopy("Reveal and copy manually");
          }
        }}
      >
        {copy}
      </button>
    </div>
  );
}
export function Signup() {
  const { login } = useAuth();
  const hosted = !["localhost","127.0.0.1","[::1]"].includes(location.hostname);
  const [issued, set] = useState<Issued>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  return (
    <div className="sign-in min-h-screen bg-bg p-6 text-white">
      <div className="card max-w-lg mx-auto mt-12 p-7">
        <a href="/login">← Sign in</a>
        <h1 className="text-2xl font-bold my-5">Create workspace</h1>
        <p className="text-slate-400 mb-4">
          {hosted ? "Permanent workspaces are invite-only. Ask the AgentShield administrator for the code." : "Save your owner key to sign in and manage agents."}
          <a href="/?demo=dashboard" className="block mt-3 text-emerald-300">Open reviewer dashboard without a code →</a>
        </p>
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            wait(true);
            fail("");
            const data = new FormData(e.currentTarget);
            try {
              if (issued) {
                await login(issued.api_key);
                location.assign("/app");
                return;
              }
              set(
                (
                  await api.post(
                    "/workspaces",
                    { name: data.get("name"), owner: data.get("owner") },
                    {
                      headers: {
                        "X-Workspace-Invite": String(data.get("invite") || ""),
                      },
                    },
                  )
                ).data,
              );
            } catch (e) {
              fail(problem(e));
            } finally {
              wait(false);
            }
          }}
        >
          {issued ? (
            <KeyCard item={issued} />
          ) : (
            <>
              <label className="block">
                Workspace name
                <input
                  className="input w-full"
                  required
                  minLength={2}
                  maxLength={100}
                  name="name"
                />
              </label>
              <label className="block">
                Owner name
                <input
                  className="input w-full"
                  required
                  minLength={2}
                  maxLength={100}
                  name="owner"
                />
              </label>
              <label className="block">
                {hosted?"Invitation code":"Invitation code (optional in local lab)"}
                <input type="password" required={hosted} className="input w-full" name="invite" />
              </label>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="btn-primary">
            {issued ? "I saved my key · Open workspace" : "Create workspace"}
          </button>
        </form>
      </div>
    </div>
  );
}

function ConnectionCheck({ item }: { item: Issued }) {
  const [result, show] = useState("");
  const [busy, wait] = useState(false);
  const cache = useQueryClient();
  async function check() {
    wait(true);
    try {
      // Isolate the agent request from the dashboard owner’s Axios session.
      const base = API_URL + "/api/v1";
      const response = await fetch(base + "/agents/token", {
        method: "POST",
        credentials: "omit",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: item.api_key }),
        signal: AbortSignal.timeout(15000),
      });
      if (!response.ok) throw new Error("The gateway rejected this key.");
      const {access_token: token, signing_key} = await response.json();
      if (!item.agent.scopes.includes("use:read_order")) {
        show("Key verified. No tool requested.");
        return;
      }
      const body = JSON.stringify({tool: "read_order", arguments: {order_id: "101"}});
      const bytes = new TextEncoder();
      const hex = (v: Uint8Array) => Array.from(v, b => b.toString(16).padStart(2, "0")).join("");
      const stamp = String(Math.floor(Date.now() / 1000));
      const nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
      const authorization = "Bearer " + token;
      const digest = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes.encode(authorization))));
      const key = await crypto.subtle.importKey("raw", bytes.encode(signing_key),
        {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
      const signedPayload = ["POST /api/v1/decide", stamp, nonce, digest, body].join("\n");
      const signature = await crypto.subtle.sign("HMAC", key, bytes.encode(signedPayload));
      const decision = await fetch(base + "/decide", {
        method: "POST",
        credentials: "omit",
        headers: {
          "Content-Type": "application/json",
          Authorization: authorization,
          "x-shield-time": stamp,
          "x-shield-nonce": nonce,
          "x-shield-signature": hex(new Uint8Array(signature)),
        },
        body,
        signal: AbortSignal.timeout(15000),
      });
      const data = await decision.json();
      if (!decision.ok)
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Check the signing profile.",
        );
      show(
        "Key verified · read_order · " +
          data.verdict +
          " · " +
          data.decision_id,
      );
      void cache.invalidateQueries({ queryKey: ["decisions"] });
      void cache.invalidateQueries({ queryKey: ["decisions-stats"] });
    } catch (e) {
      show(e instanceof Error ? e.message : "Connection failed");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="mb-4">
      <button className="btn-primary" onClick={check} disabled={busy}>
        {busy ? "Testing…" : "Test connection"}
      </button>
      <p className="text-sm mt-2 break-all" role="status">
        {result ||
          (item.agent.scopes.includes("use:read_order")
            ? "Checks the key and logs a read_order decision for order 101. No order is retrieved."
            : "Checks authentication without executing a tool.")}
      </p>
    </div>
  );
}

export function AgentManager() {
  const qc = useQueryClient();
  const me = useQuery<Identity>({
    queryKey: ["owner"],
    queryFn: async () => (await api.get("/agents/me")).data,
  });
  const members = useQuery<Identity[]>({
    queryKey: ["agent-directory"],
    queryFn: async () => (await api.get("/agents")).data,
  });
  const [item, set] = useState<Issued>();
  const [selected, select] = useState("");
  const [open, toggle] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  if (
    !me.data?.scopes.some((s) =>
      ["workspace:owner", "admin", "superadmin"].includes(s),
    )
  )
    return null;
  async function perform(path: string, data?: object) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const result = await api.post(path, data);
      select(result.data.agent.id);
      set(result.data);
      toggle(false);
      qc.invalidateQueries({ queryKey: ["agent-directory"] });
      qc.invalidateQueries({ queryKey: ["enrollment"] });
    } catch (e) {
      fail(problem(e));
    } finally {
      wait(false);
    }
  }
  return (
    <section className="card p-5 mb-5 space-y-4">
      <div className="flex justify-between gap-3 items-center">
        <h2 className="font-semibold text-lg">Connect your agents</h2>
        {!item && (
          <button
            className="btn-primary"
            onClick={() => {
              toggle(!open);
              fail("");
            }}
          >
            {open ? "Cancel" : "+ Add agent"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-red-300">
          {error}
        </p>
      )}
      {open && (
        <form
          className="grid md:grid-cols-2 gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.currentTarget);
            const tools = [
              ...new Set([
                ...d.getAll("tools"),
                ...String(d.get("custom"))
                  .split(",")
                  .map((s) => s.trim())
                  .filter(Boolean),
              ]),
            ];
            if (!tools.length) return fail("Grant at least one tool.");
            void perform("/workspaces/agents", {
              name: d.get("name"),
              role: d.get("role"),
              description: d.get("description"),
              tools,
            });
          }}
        >
          <label>
            Agent name
            <input
              className="input w-full"
              name="name"
              required
              minLength={2}
              maxLength={100}
            />
          </label>
          <label>
            Role
            <input
              className="input w-full"
              name="role"
              defaultValue="support"
              required
              pattern="[a-z][a-z0-9_]{1,39}"
            />
          </label>
          <label>
            Description
            <input className="input w-full" name="description" />
          </label>
          <label>
            Custom tools, comma separated
            <input
              className="input w-full"
              name="custom"
              placeholder="search_docs, read_invoice"
            />
          </label>
          <fieldset className="md:col-span-2">
            <legend className="mb-2">Tools the agent may propose</legend>
            <p className="mb-3 text-slate-400 text-sm">
              For the sample planner, select read_order, refund_order and
              wire_funds_offshore. Use a dedicated test identity.
            </p>
            <div className="flex gap-4 flex-wrap">
              {[
                "read_order",
                "read_customer",
                "refund_order",
                "send_email",
                "wire_funds_offshore",
              ].map((tool) => (
                <label key={tool}>
                  <input type="checkbox" name="tools" value={tool} /> {tool}
                </label>
              ))}
            </div>
          </fieldset>
          <button className="btn-primary justify-self-start" disabled={busy}>
            Generate agent key
          </button>
        </form>
      )}
      {item && (
        <div>
          <KeyCard item={item} />
          <Playground key={item.agent.id} agent={item.agent} />
          <ConnectionCheck item={item} />
          <h3 className="font-bold">Connect from Python</h3>
          <p className="my-2 text-sm">
            Set AGENTSHIELD_API_KEY in the agent process. Install the AgentShield Python SDK from backend/sdk/python_sdk.
            For enrolled profiles also set AGENTSHIELD_SIGNING_SECRET.
          </p>
          <pre className="bg-slate-950 p-4 overflow-auto text-xs">{`from shield.client import ShieldClient
client = ShieldClient(api_url="${API_URL}")
decision = client.decide(tool="${item.agent.scopes.find((s) => s.startsWith("use:"))?.slice(4)}", arguments={})
print(decision.verdict, decision.decision_id)
# Only run the tool on ALLOW. Respect masked_arguments.`}</pre>
          <button className="btn-ghost mt-3" onClick={() => set(undefined)}>
            Done · hide key
          </button>
        </div>
      )}
      {!open &&
        !item &&
        members.data
          ?.filter((a) => a.scopes.includes("managed"))
          .map((a) => (
            <div
              key={a.id}
              className="flex flex-wrap gap-3 justify-between text-sm"
            >
              <div>
                <strong>{a.name}</strong> · {a.role} · {a.status}
                <div className="text-slate-400 break-all">
                  {a.scopes
                    .filter((s) => s.startsWith("use:"))
                    .map((s) => s.slice(4))
                    .join(", ")}
                </div>
              </div>
              {a.status === "active" && (
                <button
                  className="btn-primary"
                  onClick={() => select(selected === a.id ? "" : a.id)}
                >
                  {selected === a.id ? "Close playground" : "Open playground"}
                </button>
              )}
              {a.status === "active" && (
                <button
                  className="btn-ghost"
                  disabled={busy}
                  onClick={() => {
                    if (
                      confirm(
                        "Replace the key for " +
                          a.name +
                          "? The old key and sessions will stop working.",
                      )
                    )
                      void perform("/workspaces/agents/" + a.id + "/rotate");
                  }}
                >
                  Rotate key
                </button>
              )}
              {selected === a.id && (
                <div className="w-full min-w-0">
                  <Playground agent={a} />
                </div>
              )}
            </div>
          ))}
    </section>
  );
}
