import {writeFile} from "node:fs/promises"
import {build} from "vite"
import react from "@vitejs/plugin-react"

const [bundle] = await build({
  configFile:false, plugins:[react()],
  define:{"process.env.NODE_ENV":JSON.stringify("production")},
  build:{write:false,lib:{entry:"src/standalone.tsx",name:"AgentShieldDemo",formats:["iife"]}}
})
const js = bundle.output.find(item=>item.type==="chunk").code
const css = bundle.output.find(item=>item.fileName.endsWith(".css")).source
await writeFile("../docs/review/AgentShield-demo.html",`<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>AgentShield | Interactive demo</title>
<style>body{margin:0}*{box-sizing:border-box}${css}</style>
<div id="root">Download this file and open it in Chrome or Edge with JavaScript enabled to run the interactive demo.</div><script>${js.replaceAll("</script","<\\/script")}</script></html>`)
