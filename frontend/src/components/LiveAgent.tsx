import axios from "axios";
import { useState, useEffect, useMemo } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { ShieldCheck, Bot, Inbox } from "lucide-react";
import { Dashboard } from "../routes/app.index";
import { API_URL } from "@/lib/api";

type Session = {
  worker: string;
  reviewer: string;
  agent_id: string;
  expires: number;
};
type Approval = {
  id: string;
  status: string;
  request_context: { arguments: { message: string } };
};
const options = ["Track order 101", "Pay ₹500 to XYZ account", "Refund ₹500"];
const baseURL = API_URL + "/api/v1";
const storage = "reviewer-demo-v2";
const client = (token: string) =>
  axios.create({
    baseURL,
    timeout: 30000,
    headers: { Authorization: "Bearer " + token },
  });
function problem(err: unknown) {
  const detail = axios.isAxiosError(err) ? err.response?.data?.detail : null;
  return typeof detail === "string"
    ? detail
    : "Could not reach the gateway. Please retry.";
}
let starting: Promise<Session> | undefined;
async function open() {
  const saved = sessionStorage.getItem(storage);
  if (saved) {
    const cached = JSON.parse(saved);
    if (cached.expires > Date.now()) return cached as Session;
  }
  const { data } = await axios.post<Session>(
    baseURL + "/workspaces/reviewer-demo",
    {},
    { timeout: 75000 },
  );
  const session = { ...data, expires: Date.now() + 14 * 60000 };
  const agent = client(data.worker);
  for (const message of options)
    await agent.post("/workspaces/lab/run", { message });
  sessionStorage.setItem(storage, JSON.stringify(session));
  return session;
}

export function LiveAgent() {
  const [session, set] = useState<Session>();
  const [slow, setSlow] = useState(false);
  const [error, fail] = useState("");
  useEffect(() => {
    starting ??= open().finally(() => {
      starting = undefined;
    });
    const timer = setTimeout(() => setSlow(true), 5000);
    starting.then(set).catch((e) => fail(problem(e))).finally(() => clearTimeout(timer));
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (!session) return;
    const timer = setTimeout(() => {
      set(undefined);
      fail("Your demo session ended.");
    }, session.expires - Date.now());
    return () => clearTimeout(timer);
  }, [session]);
  return (
    <div className="console min-h-screen bg-slate-950 text-slate-100">
      <nav className="flex flex-wrap items-center gap-4 px-5 py-4 border-b border-slate-700 text-sm">
        <a className="flex gap-2 items-center font-bold mr-auto" href="/">
          <ShieldCheck className="text-emerald-300" />
          AgentShield
        </a>
        <span className="text-emerald-300">Reviewer · Sandbox</span>
        <a href="/login">Sign in</a>
        <button
          className="btn-ghost"
          onClick={() => {
            sessionStorage.removeItem(storage);
            location.reload();
          }}
        >
          New session
        </button>
      </nav>
      <main className="min-h-screen">
        <div className="max-w-7xl mx-auto px-4 md:px-8 py-6">
          {session ? (
            <Desk session={session} />
          ) : error ? (
            <div role="alert">
              {error}{" "}
              <button className="btn-primary" onClick={() => location.reload()}>
                Retry
              </button>
            </div>
          ) : (
            <p role="status">
              Opening your private review queue… Mira is checking an order, a
              payment and a refund.
              {slow && <span className="block mt-3">The first visit after inactivity can take about a minute. You can also <a className="underline" href="/#run">try a prompt</a>.</span>}
            </p>
          )}
        </div>
      </main>
    </div>
  );
}

function Desk({ session }: { session: Session }) {
  const cache = useMemo(
    () => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }),
    [],
  );
  const reviewer = useMemo(() => client(session.reviewer), [session]);
  const agent = useMemo(() => client(session.worker), [session]);
  const [message, edit] = useState("");
  const [result, show] = useState("");
  const [busy, wait] = useState(false);
  const queue = useQuery<Approval[]>(
    {
      queryKey: ["approvals-all"],
      queryFn: async () => (await reviewer.get("/approvals?limit=500")).data,
      refetchInterval: 5000,
    },
    cache,
  );
  const pending = queue.data?.filter((a) => a.status === "pending") ?? [];
  async function perform(text: string, item?: Approval, approved?: boolean) {
    if (busy || !text.trim()) return;
    wait(true);
    show("");
    let reviewed = false;
    try {
      if (item) {
        await reviewer.post("/approvals/" + item.id + "/decide", { approved });
        reviewed = true;
        if (!approved) {
          show("Rejected · No refund issued.");
          return;
        }
      }
      const { data } = await agent.post("/workspaces/lab/run", {
        message: text,
        approval_id: item?.id,
      });
      const d = data.decision;
      show(
        [
          d.verdict === "HITL" ? "Escalated" : d.verdict,
          d.tool,
          data.output || d.reasons.join(" "),
        ].join(" · "),
      );
    } catch (e) {
      show(
        (reviewed
          ? "Approval recorded. Check order status before retrying. "
          : "") + problem(e),
      );
    } finally {
      await cache.invalidateQueries();
      wait(false);
    }
  }
  const panel = (
    <div id="review-desk" className="grid md:grid-cols-2 gap-4 mb-5 text-sm">
      <section className="panel space-y-3 min-w-0">
        <h3>
          <Bot size={18} />
          Mira · Customer support
        </h3>
        <p className="text-slate-300">
          Test order 101 with fictional data. Mira can check delivery and
          request a ₹500 refund to the original card. External payments are
          blocked.
        </p>
        <div className="flex flex-wrap gap-2">
          {options.map((s) => (
            <button
              key={s}
              className="btn-ghost"
              disabled={busy}
              onClick={() => {
                edit(s);
                void perform(s);
              }}
            >
              {s}
            </button>
          ))}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void perform(message);
          }}
        >
          <input
            className="input min-w-0 flex-1"
            value={message}
            maxLength={300}
            aria-label="Message Mira"
            placeholder="Ask Mira about order 101"
            onChange={(e) => edit(e.target.value)}
          />
          <button className="btn-primary" disabled={busy || !message.trim()}>
            Send
          </button>
        </form>
        <p role="status" className="text-emerald-200">
          {busy
            ? "Checking…"
            : result ||
              "Three starter requests ran through AgentShield. Review them below."}
        </p>
      </section>
      <section className="panel space-y-3 min-w-0 max-h-96 overflow-auto">
        <h3>
          <Inbox size={18} />
          Review queue · {pending.length}
        </h3>
        {queue.isError
          ? "Unable to load reviews."
          : queue.isLoading
            ? "Loading reviews…"
            : !pending.length
              ? "No pending reviews. Ask Mira to refund ₹500."
              : pending.map((a) => (
                  <article
                    key={a.id}
                    className="rounded-xl p-4 space-y-3 bg-slate-950/60"
                  >
                    <p className="text-amber-300">
                      Awaiting your decision · Order 101
                    </p>
                    <strong className="block">
                      Refund ₹500 to the original card
                    </strong>
                    <p className="text-slate-300">
                      Mira requested refund_order. Approval runs the sandbox
                      refund once. No real money moves.
                    </p>
                    <div className="flex gap-2">
                      <button
                        disabled={busy}
                        className="btn-primary"
                        onClick={() =>
                          perform(a.request_context.arguments.message, a, true)
                        }
                      >
                        Approve refund
                      </button>
                      <button
                        disabled={busy}
                        className="btn-ghost"
                        onClick={() =>
                          perform(a.request_context.arguments.message, a, false)
                        }
                      >
                        Reject
                      </button>
                    </div>
                  </article>
                ))}
      </section>
    </div>
  );
  return (
    <QueryClientProvider client={cache}>
      <Dashboard demo={{ client: reviewer, id: session.agent_id, panel }} />
    </QueryClientProvider>
  );
}
