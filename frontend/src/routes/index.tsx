import {useEffect} from "react"
import {API_URL} from "@/lib/api"
import {LiveAgent} from "../components/LiveAgent"
import {createFileRoute, Link} from "@tanstack/react-router"
import {ArrowRight, ArrowUpRight, ShieldCheck, ArrowDown} from "lucide-react"
import {useAuth} from "@/lib/auth"
import {PromptDemo} from "../components/PromptDemo"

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


function Landing(){
  const {isAuthenticated}=useAuth()
  const demo=Route.useSearch({select: search => (search as {demo?:string}).demo})
  useEffect(() => {
    if (demo === "dashboard") return
    // Wake the gateway once without creating a session or submitting a prompt.
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 60000)
    fetch(API_URL + "/api/v1/health", {credentials:"omit", signal:controller.signal})
      .catch(() => undefined).finally(() => clearTimeout(timer))
    return () => { clearTimeout(timer); controller.abort() }
  }, [demo])
  if(demo==="dashboard") return <LiveAgent/>
  const destination=isAuthenticated?"/app":"/login"
  return <div className="review">
    <nav><a href="/" className="wordmark"><ShieldCheck size={30}/> AgentShield</a>
      <a href="#run">Demo</a><a href="#metrics">Evaluation</a>
      <Link className="enter" to={destination}>{isAuthenticated?"Dashboard":"Sign in"} <ArrowUpRight size={17}/></Link></nav>
    <section className="intro"><div>
      <small><i/> AI AGENT SECURITY</small>
      <h1>Stop AI agents from taking risky actions <em>without approval.</em></h1>
      <p>AgentShield checks each tool call before it runs. A support agent can look up an order, needs approval for a refund and can’t send money to another account.</p>
      <div className="actions"><a className="primary" href="#run">Try a prompt <ArrowDown size={17}/></a>
      {isAuthenticated?<Link to="/app">Open dashboard <ArrowRight size={17}/></Link>:<a href="/?demo=dashboard">Open reviewer dashboard <ArrowRight size={17}/></a>}</div>
    </div><Layers/></section>
    <PromptDemo/>
    <section id="metrics">
      <small>02 / OFFLINE CLASSIFIER EVALUATION</small>
      <h2>How well did the detector generalize?</h2>
      <p>This earlier offline test measured how often the detector spotted malicious instructions in text. It used {data.train} deepset training prompts and a {data.threshold.toFixed(2)} threshold. It does not measure how many unsafe actions the gateway prevents.</p>
      {[data.external, data].map(({dataset, evaluated, hybrid:m}) => (
        <article key={dataset} style={{marginTop:32}}>
          <h3><a href={"https://huggingface.co/datasets/"+dataset}>{dataset}</a> · {evaluated.toLocaleString("en-US")} prompts</h3>
          <p>Flagged {m.tp} of {m.tp+m.fn} injections, missed {m.fn} and incorrectly flagged {m.fp} of {m.fp+m.tn} benign prompts.</p>
          <div className="scores">{[["Precision",m.precision],["Recall",m.recall],["F1 score",m.f1],["False positive rate",m.fpr]].map(([label,n])=><div key={label}>{label}<b>{(Number(n)*100).toFixed(1)}%</b></div>)}</div>
        </article>
      ))}
      <p>We excluded {data.external.excluded} duplicate or overlapping prompts from the external test. The detector flagged about two thirds of harmless prompts in that test. That’s why a classifier flag alone never blocks a tool call.</p>
    </section>
  </div>
}
