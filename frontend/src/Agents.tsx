import {useManual} from './hooks/useManual'
import {HelpButton} from './Help'
import {Table} from './components'
import {useState,useContext} from 'react'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from './services/api'
import {useControls} from './controls'
import {Stock} from './Stock'
import {Journey,useEvents} from './Timeline'

const providerHints:Record<string,string>={
 timeout:'Maximum wait for a provider response in seconds.', retries:'Extra connection attempts after a failure.',
 tokens:'Maximum generated output length, measured in model tokens.', rate:'Used for estimates only. Enter USD per million tokens.',
 budget:'Estimated per-request limit in USD. Zero disables the check.'
}
function useProviders(){
 return useManual({queryKey:['providers'],queryFn:()=>api('providers'),retry:false})
}
export function Providers(){
 const {data,error}=useProviders()
 const [choice,pick]=useState('')
 const client=useQueryClient()
 const save=useMutation({mutationFn:(body:Row)=>api('providers',body),onSuccess:data=>client.setQueryData(['providers'],data)})
 if(!data)return <section>{error?.message||'Loading…'}</section>
 const provider=choice||data.default||'Ollama'
 const cfg=data.profiles[provider]
 return <>
 <section><b>Default provider · {data.default||'None'}</b>
 <p>Credentials stay on the server after saving. Research sends the selected candles to the configured provider. Performance review sends aggregate paper statistics. Guardian uses its own local model or technical fallback.</p>
 <form className="auth-form" key={provider+save.submittedAt} onSubmit={e=>{
   e.preventDefault()
   const body:Row=Object.fromEntries(new FormData(e.currentTarget))
   save.mutate({...body,provider,clear:body.clear==='on'})
 }}>
 <label>Provider<select value={provider} onChange={e=>pick(e.target.value)}>{Object.keys(data.profiles).map(p=><option key={p}>{p}</option>)}</select></label>
 <label>Research model<input required name="model" defaultValue={cfg.model}/></label>
 <label>Performance model (optional)<input name="reviewModel" defaultValue={cfg.reviewModel}/></label>
 {provider!=='Ollama'&&<><label>API key<input type="password" name="key" autoComplete="new-password" placeholder={cfg.configured?'Saved · blank keeps current key':'Enter key'}/></label>
 <label><input type="checkbox" name="clear"/> Delete saved key</label></>}
 {Object.entries({timeout:['Timeout in seconds',30],retries:['Connection retries',0],tokens:['Output token limit',512],rate:['Estimated USD per million tokens',0],budget:['Estimated USD cap per request · 0 disables',0]}).map(([name,[label,value]])=>
 <label key={name}>{label}<input type="number" step="any" min="0" required title={providerHints[name]} name={name} defaultValue={cfg[name]??value}/></label>)}
 <button disabled={save.isPending}>Save as default</button>
 <p role="status">{save.error?.message||(save.isSuccess?'Saved':'')}</p></form></section>
 <Research kind="test"/></>
}

export function Research({kind='stock'}:{kind?:string}){
 const {stock:{symbol,minutes,journey,source},open}=useContext(Stock)!
 const providers=useProviders()
 const {ai_analysis}=useControls()
 const client=useQueryClient()
 const run=useMutation({mutationFn:()=>api('research',{kind,symbol,minutes,source,journey,key:crypto.randomUUID()}),onSettled:()=>client.invalidateQueries({queryKey:['timeline']})})
 const name=providers.data?.default
 const cfg=providers.data?.profiles[name]
 const result=run.data
 return <section><h3>{kind==='strategy'?'AI-assisted strategy review':kind==='test'?'Connection check':kind==='review'?'Review closed paper trades':'AI research · '+symbol}</h3>
 <p>{kind==='stock'?'Uses the last eight completed candles. ':''}Advisory only. No orders or configuration changes. Provider usage may incur charges.</p>
 {!ai_analysis?'AI analysis disabled in Profile':providers.error?.message||(!cfg?.configured?<button onClick={()=>open('/providers')}>Configure AI provider</button>:
 <div className="controls"><strong>{name} · {kind==='review'&&cfg.reviewModel||cfg.model}</strong>
 <button disabled={run.isPending} onClick={()=>run.mutate()}>{run.isPending?'Running…':kind==='strategy'?'Request AI review':kind==='test'?'Test saved connection':kind==='review'?'Generate review':'Analyse stock'}</button></div>)}
 {run.error&&<div className="notice">{run.error.message}</div>}
 {result&&<><p className="whitespace-pre-wrap">{result.output.report}</p>
 <p>{result.input?.source} {result.input?.fetchedAt}</p>
 <p>{result.provider} · {result.model} · {result.ms} ms · Tokens {result.output.tokens??'unreported'} · Estimated USD {result.output.estimatedUSD??'unknown'}</p>
 <Journey symbol={result.symbol} trace={result.correlation_id}/></>}
 </section>
}
const registry=[
 ['StockDiscoveryAgent','Rank and shortlist a universe','/scanner','discovery'],
 ['StockAnalysisAgent','Research one symbol with the saved model','/research','ai'],
 ['StrategySelectorAgent','Compare rule performance and current signals','/compare','comparison'],
 ['PositionGuardianAgent','Check long exposure and exit rules','/positions','guardian'],
 ['RiskAssessmentAgent','Validate entries at submission and monitor limits','/risk','risk'],
 ['PerformanceEvaluationAgent','Review realised results and evidence','/review','review']
]
export function Agents({desk}:{desk:Row}){
 const {open}=useContext(Stock)!
 const {ai_analysis}=useControls()
 const events=useEvents()
 const client=useQueryClient()
 const flags=useManual({queryKey:['agents'],queryFn:()=>api('agents')})
 const toggle=useMutation({mutationFn:(body:Row)=>api('agents',body),onSuccess:result=>client.setQueryData(['agents'],result)})
 const schedule=useManual({queryKey:['schedule'],queryFn:()=>api('schedule')})
 const providers=useProviders()
 return <><p>Last recorded activity in the recent event window. Open a service to configure or run it. Risk checks always run on submission.</p>
 <div role="status">{toggle.error?.message||flags.error?.message}</div>
 <div className="walletGrid">{registry.map(([name,description,path,channel])=>{
  const rows:Row[]=(events.data?.rows||[]).filter((e:Row)=>e.agent===name||
   (channel==='guardian'&&e.channel==='guardian')||(channel==='risk'&&e.module==='M4')||(channel==='discovery'&&e.module==='M1'))
  const latest=rows[0]
  const live=channel==='discovery'&&desk.scanner?.status==='RUNNING'
  const model=['ai','review'].includes(channel)
  const paused=flags.data?.[channel]===false
  const state=paused?'Paused':model?(!ai_analysis?'Disabled':providers.data?.profiles?.[providers.data.default]?.configured?'Enabled':'Unconfigured'):channel==='discovery'?(schedule.data?.enabled?'Scheduled':'Manual'):'Enabled'
  return <section key={name}><strong>{name}</strong><HelpButton path={path} label={name}/><h3>{description}</h3>
  <p>{state} · {live?'Running':latest?.status==='FAILED'?'Last run failed':latest?.status==='RUNNING'?'Last recorded start':'On demand / monitoring'}</p>
  <p>Last event · {latest?.at||'Unavailable'}</p>
  {channel==='discovery'&&<p>Next · {schedule.data?.next||'Unscheduled'}</p>}
  <div className="controls"><button onClick={()=>open(path)}>{{ai:'Open research',comparison:'Compare strategies',risk:'View limits',review:'Review performance',guardian:'Open positions',discovery:'Open scanner'}[channel]}</button>
  {channel!=='risk'&&<button disabled={!flags.data||toggle.isPending} onClick={()=>toggle.mutate({agent:channel,enabled:paused})}>{paused?'Resume':'Pause'} {channel==='guardian'?'analysis':'agent'}</button>}</div>
  {channel==='guardian'&&<small>Pausing analysis keeps exit protection active.</small>}
  {channel==='review'&&<label><input type="checkbox" checked={!!flags.data?.weekly} disabled={!flags.data||toggle.isPending} onChange={e=>toggle.mutate({agent:'weekly',enabled:e.target.checked})}/> Send aggregate performance to the saved model Fridays at 16:00 IST. Usage charges may apply.</label>}
  <details><summary>Execution history · {rows.length}</summary>{rows.map(e=><details key={e.id}><summary>{e.at} · {e.action} · {e.status}</summary><pre>{JSON.stringify(e,null,2)}</pre></details>)}</details></section>
 })}</div></>
}

export function Outcomes(){
 const {data,error}=useManual({queryKey:['outcomes'],queryFn:()=>api('outcomes')})
 return <><section><b>{data?.exits??0} recent paper exits · {data?.linked??0} with linked evidence</b>
 <p>Up to 500 exits, including partial sales. Each group uses the latest linked observation before entry. A prior AI report does not establish that a recommendation was followed. Missing links and untraded candidates are excluded from attribution. Long exits include estimated charges.</p></section>
 {error?.message||(data?<Table rows={data.rows}/>:'Loading performance…')}</>
}