import {createFileRoute, Link} from "@tanstack/react-router"
import {useState} from "react"
import {ArrowRight, ArrowUpRight, ShieldCheck, ArrowDown, Download, Bot, Fingerprint} from "lucide-react"
import {useAuth} from "@/lib/auth"
import events from "../trace.json"
import data from "../evaluation.json"
import "../review.css"

export const Route = createFileRoute("/")({component: Landing})

function Layers(){
  return <svg className="layers" viewBox="0 0 540 370" aria-label="Three layers of gateway checks" role="img">
    <defs>
      <pattern id="dots" width="17" height="17" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#a8bbad"/></pattern>
      <linearGradient id="glass" x2="1" y2="1"><stop stopColor="#baffca"/><stop offset="1" stopColor="#42d995"/></linearGradient>
    </defs>
    <rect width="540" height="370" fill="url(#dots)"/>
    {[2,1,0].map(i=><g key={i} transform={'translate(0 '+i*65+')'}>
      <path d="M52 112L241 20 430 112V127L241 220 52 127Z" fill={i===0?"#18b77c":"#0c423b"} stroke="#093931" strokeWidth="2"/>
      <path d="M52 112L241 20 430 112 241 205Z" fill={i===0?"url(#glass)":i===1?"#e9fff3":"#83c8ae"} stroke="#093931" strokeWidth="2"/>
      <path d="M77 112L241 32 405 112 241 192Z" fill="none" stroke="#126453" strokeDasharray="4 5"/>
      <path d="M339 166H450l16 -16h51" fill="none" stroke="#13483e"/>
      <circle cx="339" cy="166" r="4" fill="#113d35"/>
      <text x="514" y="140" textAnchor="end" fontFamily="monospace" fontSize="13" fill="#093931">{["IDENTITY","POLICY","AUDIT"][i]}</text>
    </g>)}
    <g transform="translate(241 110) scale(1 .62) rotate(-14)">
      <path d="M0 -87Q32 -63 78 -57V-9Q78 42 0 86Q-78 42 -78 -9V-57Q-32 -63 0 -87" fill="#073d34"/>
      <path d="M-34 -4L-8 24 39 -29" stroke="#a3ffbc" strokeWidth="14" fill="none" strokeLinecap="round"/>
    </g>
  </svg>
}

const labels:Record<string,string>={ALLOW:"Allowed",BLOCK:"Blocked",HITL:"Review",REJECT:"Rejected"}
const agentNames = [...new Set(events.map(event => event.agent))]
const firstReview = events.findIndex(event => event.result === "HITL")
const initialRequest = Math.max(0, firstReview)

function Landing(){
  const {isAuthenticated}=useAuth()
  const [selected,choose]=useState(initialRequest)
  const [filter,setFilter]=useState<string | null>(null)
  const event=events[selected]
  const m=data.hybrid
  const destination=isAuthenticated?"/app":"/login"
  return <div className="review">
    <nav><a href="/" className="wordmark"><ShieldCheck size={30}/> AgentShield</a>
      <a href="#run">Demo</a><a href="#metrics">Evaluation</a>
      <Link className="enter" to={destination}>{isAuthenticated?"Dashboard":"Sign in"} <ArrowUpRight size={17}/></Link></nav>
    <section className="intro"><div>
      <small><i/> AI AGENT SECURITY</small>
      <h1>One gateway.<br/>Many <em>agents.</em></h1>
      <p>Connect agents across workflows with the Python SDK or HTTP API. Give each agent its own permissions, track its activity and review sensitive actions in one dashboard.</p>
      <div className="actions"><a className="primary" href="#run">Explore the demo <ArrowDown size={17}/></a>
      <Link to={destination}>Open dashboard <ArrowRight size={17}/></Link></div>
    </div><Layers/></section>
    <section id="run"><small>01 / RECORDED DEMO</small><h2>How AgentShield checks a request</h2>
      <p>Support and Finance are example agents in this recording. Select a request to see why it was allowed, sent for review or stopped.</p>
      <div className="filters">{[null, ...agentNames].map(name => (
        <button key={name === null ? "all" : "agent:"+name} aria-pressed={filter === name}
          onClick={() => {
            setFilter(name)
            choose(name === null ? initialRequest : events.findIndex(event => event.agent === name))
          }}>{name ?? "All"}</button>
      ))}
      <a download="agentshield-run.json" href={"data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify(events,null,2))}><Download size={16}/> Export</a></div>
      <div className="inspector"><div>{events.map((e,i)=>filter===null||filter===e.agent?<button key={i} className="event" aria-pressed={selected===i} onClick={()=>choose(i)}>
        <span>{String(i+1).padStart(2,"0")}</span><b><Bot size={17}/>{e.agent}</b><code>{e.tool}</code><strong className={e.result}>{labels[e.result]}</strong></button>:null)}</div>
        <article aria-live="polite"><Fingerprint size={36}/><small>REQUEST {String(selected+1).padStart(2,"0")} / {event.agent.toUpperCase()}</small>
        <h3>{labels[event.result]}</h3><code>{event.tool}</code>
        <p>{event.reason.replaceAll("; ",". ")}</p><footer>{event.result==="REJECT"?"Unsigned request":"Signed request"} · {event.ms} ms</footer></article></div>
    </section>
    <section id="metrics"><small>02 / CLASSIFIER EVALUATION</small><h2>How often did it catch an injection?</h2>
      <p>The classifier and rules flagged {m.tp} of {m.tp+m.fn} injections. They missed {m.fn} and flagged {m.fp} of {m.tn} benign prompts.</p>
      <div className="scores">{[["Precision",m.precision],["Recall",m.recall],["F1 score",m.f1],["False positive rate",m.fpr]].map(([label,n])=><div key={label}>{label}<b>{(Number(n)*100).toFixed(1)}%</b></div>)}</div>
      <p>Trained on {data.train} examples and evaluated on {data.evaluated} held-out examples from <a href="https://huggingface.co/datasets/deepset/prompt-injections">deepset/prompt-injections</a>. Local detector p95 was {m.p95_ms.toFixed(3)} ms. This excludes network and gateway time.</p>
    </section>
  </div>
}
