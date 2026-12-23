import { useQuery } from "@tanstack/react-query"
import { Fingerprint, ChevronDown } from "lucide-react"
import { api } from "@/lib/api"

type Agent = {name:string; status:string; configured:boolean; units:number; budget:number; points:number; tools:string[]; samples:number}
type Overview = {enforced:boolean;available:boolean;agents:Agent[]}
export function useEnrollment(){
  return useQuery<Overview>({queryKey:["enrollment"],queryFn:async()=>(await api.get("/agents/security/overview")).data,refetchInterval:5000})
}
export default function Enrollment(){
  const {data, isError}=useEnrollment()
  const registry = useQuery<{id:string; name:string; status:string}[]>({
    queryKey:["agent-directory"],
    queryFn:async()=>(await api.get("/agents")).data,
    refetchInterval:15000,
  })
  const enrolled = new Set(data?.agents.map(agent => agent.name))
  const others = registry.data?.filter(agent => !enrolled.has(agent.name))
  return <section className="enrollment">
    <div className="signature"><Fingerprint size={27}/><div><h3>Workspace agents</h3>
    <p>{isError?"Unable to load enrollment":!data?"Checking settings…":data.enforced?"Signed requests required on /decide":"Session signatures required on /decide"}</p></div>
    <span>{registry.data ? registry.data.length+" registered" : registry.isError ? "Directory unavailable" : "Loading…"}
      {data?.enforced && <> · {data.agents.length} enrolled for signing</>}</span></div>
    {data && !!others?.length && <details className="directory">
      <summary><b>{data.enforced ? "Without signing profiles" : "Registered identities"} ({others.length})</b><ChevronDown size={16}/></summary>
      <div className="grants">{others.map(agent => <code key={agent.id}>{agent.name} · {agent.status}</code>)}</div>
    </details>}
    {data?.enforced && !data.available && <p role="alert">Shared counters unavailable. Enrolled requests are paused.</p>}
    {data?.agents.map(a=><details key={a.name}>
      <summary><div><b>{a.name}</b><p>{a.status} · {a.configured?"Key configured":"Key missing"}</p></div>
        <div><b>{data.available?a.points:"—"}</b><p>Risk · 15 min</p></div>
        <div><b>{data.available?a.units:"—"} / {a.budget}</b><p>Daily units</p></div>
        <div><b>{a.tools.length}</b><p>Tools</p></div><ChevronDown size={16}/></summary>
      <div className="grants">{a.tools.map(t=><code key={t}>{t}</code>)}
      <p>{!data.available?"Baseline unavailable":a.samples>=20?"Volume baseline active":a.samples+" of 20 active minutes for baseline"}</p></div>
    </details>)}
  </section>
}
