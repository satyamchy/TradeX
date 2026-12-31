import {useEffect,useState} from 'react'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from '../services/api'
import {Chart} from '../Chart'
import {money} from '../components'
import {Journeys,Orders} from './Journeys'
import {Sessions} from './Sessions'
import {AgentHealth} from './AgentHealth'
import {Setup,Curve} from './Setup'
import './command.css'

function pct(a:number,b:number){return b?(100*a/b).toFixed(1)+'%':'—'}

function Agents({s}:{s?:Row}){
 const active=s?.status==='Running'
 return <div className={'cc-orbit '+(active?'is-running':'')}>
  <div className="cc-hub"><b>{s?.pending?'Review':s?.working?'Routing':s?.position?'Holding':s?.status||'Ready'}</b>
   <small>{s?.config.strategy||'No session'}</small></div>
  <div className="cc-node discover">Stock Discovery<small>{s?.stats.discovered??0} screened</small></div>
  <div className="cc-node analyse">Stock Analysis<small>{s?.latest[0]?.decision||'Idle'}</small></div>
  <div className="cc-node guard">Position Guardian<small>{s?.position?.symbol||'Flat'}</small></div>
 </div>
}

export function CommandCenter({state:s,account}:{state?:Row,account?:Row}){
 const client=useQueryClient()
 const [focus,select]=useState('')
 const [symbol,pick]=useState('')
 const [setup,show]=useState(false)
 const change=useMutation({mutationFn:(body:Row)=>api(body.action==='Advance'?'command/advance':'command',{session_id:s?.id,key:crypto.randomUUID(),...body}),
  onSuccess:state=>{
   if(!state)return
   client.setQueryData(['desk'],(d:Row)=>({...d,command:state}))
   client.invalidateQueries({queryKey:['journeys']})
   client.invalidateQueries({queryKey:['sessions']})
   if(state.id!==s?.id)select('')
   if(state.status==='Running')show(false)
  }})
 const send=(action:string)=>change.mutate({action,approval:s?.pending?.approval})
 const p=s?.position, a=s?.pending, stats=s?.stats
 const locked=!!s&&(!['Stopped','Emergency'].includes(s.status)||!!p||!!s.working)
 const cfg=s?.config
 const agent=s?.autopilot
 const active=!!agent&&(s?.status==='Running'||!!p)
 const saved=cfg?.mode==='PAPER'&&!s?.demo?cfg:undefined
 const [symbols,setSymbols]=useState<string>()
 const selection=symbols??saved?.watchlist.join(', ')??'RELIANCE, INFY, TCS'
 const watchlist=selection.trim().toUpperCase().split(/[,\s]+/).filter(Boolean)
 useEffect(()=>{
   if(!active)return
   const timer=window.setInterval(()=>{
     if(!document.hidden&&!client.isMutating())void client.getQueryCache().find({queryKey:['desk']})?.fetch().catch(()=>{})
   },15000)
   return ()=>window.clearInterval(timer)
 },[active,client])
 const current=s?.charts?.[symbol]?symbol:Object.keys(s?.charts||{})[0]
 const rows:Row[]=s?.latest||[]
 const metrics=stats?{'Capital':money(+cfg.capital+ +stats.net),'Realized':money(stats.net),'Open P&L':money(p?.unrealized??0),
  'Daily P&L':money(s!.daily.net),'Costs':money(stats.fees),'Win rate':pct(stats.wins,stats.closed)}:{}
 return <div className="cc">
  <section className="cc-auto">
   <div className="cc-bar">
    <h2>Paper autopilot</h2>
    <a href="#/settings">Dhan settings</a>
    <strong role="status">{active&&agent.heartbeat&&Date.now()-Date.parse(agent.heartbeat)>150000?'Worker overdue':agent?.status||'Off'}</strong>
    {!locked&&<button className="cc-primary" disabled={change.isPending||!watchlist.length}
     onClick={()=>change.mutate({action:'Autopilot',config:{...saved,mode:'PAPER',execution:'Automatic',watchlist}})}>Enable autopilot</button>}
   </div>
   {!locked&&<label>NSE watchlist <input aria-label="Autopilot NSE symbols" value={selection} onChange={e=>setSymbols(e.target.value)}/></label>}
   {locked&&!agent&&<p>Stop and reconcile the current session before enabling paper autopilot.</p>}
   {agent&&<p>{agent.detail}</p>}
   <AgentHealth session={s} account={account} active={active}/>
   {active&&s?.status!=='Running'&&<p>New entries disabled · {s?.status}</p>}
   <small>Trading days · 09:15 IST · Dhan or Yahoo Finance · five-minute candles · advisory AI · simulated orders only</small>
   {!locked&&<p>{saved?.strategy||'EMA'} · {money(+(saved?.capital||100000))} paper capital · {saved?.requireApproval===false?'Wallet purchase policy applies':'Purchase approval required'} · Loss exits require approval</p>}
   {agent?.lastCycle&&<p>Last completed cycle {agent.lastCycle.slice(0,16).replace('T',' ')} IST</p>}
   {active&&agent.heartbeat&&<small>Worker last checked {agent.heartbeat.slice(0,16).replace('T',' ')} IST</small>}
   {agent?.report&&<p>{agent.report.day} · {agent.report.entries} entries · Net {money(+agent.report.net)} {agent.report.unresolved?'· Unresolved at close':''}</p>}
  </section>
  <div className="cc-bar">
   <h2>Trading Command Center</h2>
   <div className="controls">
    {s&&<strong className={cfg.mode==='LIVE'?'loss':''}>{cfg.mode} · {s.status}</strong>}
    <button onClick={()=>show(!setup)}>Advanced · Session setup</button>
    {locked&&<>
     {!agent&&<button disabled={change.isPending} onClick={()=>send('Advance')}>{cfg.mode==='LIVE'?'Run authorized LIVE cycle':'Run next cycle'}</button>}
     {['Paused','Running'].includes(s!.status)&&<button disabled={change.isPending} onClick={()=>send(s!.status==='Paused'?'Resume':'Pause')}>{s!.status==='Paused'?'Resume':'Pause'}</button>}
     <button disabled={change.isPending} onClick={()=>send('Stop')}>Stop</button>
     <button className="cc-stop" disabled={change.isPending} onClick={()=>send('Emergency')}>Emergency Stop</button>
    </>}
   </div>
  </div>
  {!agent&&s&&<small>Manual cycles only. Entries, reconciliation and exit checks run when requested. Monitor open exposure directly with the broker.</small>}
  {change.error&&<div className="notice" role="alert">{change.error.message}</div>}
  {setup&&<Setup config={cfg} locked={locked} start={v=>change.mutate(v)} busy={change.isPending}/>}
  {s&&<>
   <div className="cc-metrics">{Object.entries(metrics).map(([k,v])=><div key={k}>{k}<b>{v}</b></div>)}</div>
   <p>{cfg.execution} · {cfg.strategy} · {s.demo?'Synthetic replay':agent?.source||'Dhan'} · {cfg.watchlist.join(', ')} · {s.message}</p>
   <small>Pause and Stop block entries while monitoring continues. Emergency Stop requests an exit subject to controls, data freshness and approvals. These controls apply to this session.</small>
   {a&&<div className="notice controls">
    <b>{cfg.mode} · {a.side} {a.quantity} {a.symbol} at {money(a.limit)}</b>
    {a.side==='BUY'?'Stop '+money(a.stop)+' · Target '+money(a.target)+' · Planned risk '+money(a.risk):'Estimated net '+money(a.net)}
    <button disabled={change.isPending} onClick={()=>send('Approve')}>Approve {a.side}</button>
    <button disabled={change.isPending} onClick={()=>send('Reject')}>Reject</button>
   </div>}
   {s.working&&<div className="notice">Awaiting Dhan confirmation · {s.working.id} · Verify broker exposure directly before taking action.</div>}
   {p&&<section className="controls">
    <b>{p.symbol} × {p.quantity}</b> Entry {money(p.entry)} · Mark {money(p.mark)} · Stop {money(p.stop)} · Target {money(p.target)}
    <button onClick={()=>select(p.journey_id)}>Position journey</button>
    <button disabled={!!a||!!s.working||change.isPending} onClick={()=>send('Exit')}>Request exit</button>
   </section>}
  </>}
  <div className="cc-grid">
   <section className="cc-radar"><Agents s={s}/></section>
   <section><h3>Trading funnel</h3>
    {stats?<>{[['Purchase conversion',stats.bought,stats.discovered],['Risk rejection',stats.blocked,stats.discovered],
      ['Trade completion',stats.closed,stats.bought],['Wins',stats.wins,stats.closed]].map(([label,n,total])=>
       <div className="cc-ratio" key={label}><div>{label} · {n}/{total}<b>{pct(n,total)}</b></div>
       <progress max={total||1} value={n}/></div>)}
     <small>Cumulative realized P&amp;L</small><Curve rows={s!.equity}/></>:<p>Start a session to track discoveries, risk rejections, purchases and closed trades.</p>}
   </section>
  </div>
  {s&&<>
   <div className="cc-grid">
    <section className="min-w-0">
     {current?<><div className="controls"><select aria-label="Chart stock" value={current} onChange={e=>pick(e.target.value)}>
      {Object.keys(s.charts).map(k=><option key={k}>{k}</option>)}</select>5 min · EMA 9 / 21</div>
      <Chart bars={s.charts[current]} volume/></>:<p>Waiting for completed candles.</p>}
    </section>
    <section><h3>Execution log</h3><div className="cc-feed">
     {s.log.map((e:Row,i:number)=><button key={i} disabled={!e.journey_id} onClick={()=>select(e.journey_id)}>
      <small>{e.at.slice(11,19)} · {e.stage}</small>{e.reason}</button>)}
    </div></section>
   </div>
   <section><h3>Latest decisions</h3>
    <small>Momentum 20 · Relative volume 20 · Liquidity 15 · Strategy signal 25 · Sentiment 20 (share of watchlist above prior close). Risk gates override the score.</small>
    {rows.map(r=><button className="cc-result" key={r.journey_id} onClick={()=>{select(r.journey_id);pick(r.symbol)}}>
     <b>{r.symbol} · {r.score}</b> <span className={'cc-'+r.decision}>{r.decision}</span> {r.reason}
     <small>{Object.entries(r.points).map(([k,v])=>k+' '+v).join('  ·  ')}</small>
    </button>)}
   </section>
   {focus&&<button onClick={()=>select('')}>Show full session</button>}
   <Journeys key={s.id+focus} session={s.id} initial={focus}/>
   <Orders state={s}/>
  </>}
  <Sessions/>
 </div>
}
