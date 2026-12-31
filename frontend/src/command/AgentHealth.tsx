import {useState} from 'react'
import {useMutation} from '@tanstack/react-query'
import {api,type Row} from '../services/api'
import {money} from '../components'

const ist={timeZone:'Asia/Kolkata'}
const today=()=>new Date().toLocaleDateString('sv-SE',ist)

function Signal({name,tone,text}:{name:string,tone:string,text:string}){
 return <div><small>{name}</small><b className={tone}>{text}</b></div>
}

export function AgentHealth({session,account,active}:{session?:Row,account?:Row,active:boolean}){
 const [day,setDay]=useState(today)
 const log=useMutation({mutationFn:async(date:string):Promise<Row>=>({
  ...await api('command/paper-log?day='+date),loadedAt:new Date().toISOString()
 })})
 const agent=session?.autopilot
 const token=account?.tokenStatus
 const age=Date.now()-Date.parse(agent?.lastCycle)
 const expired=token?.expires&&Date.parse(token.expires)<=Date.now()
 const connected=token?.status==='Active'&&!expired&&!token.error
 const stale=active&&agent?.heartbeat&&Date.now()-Date.parse(agent.heartbeat)>150000
 const fresh=active&&(connected||agent?.source==='Yahoo Finance')&&!stale&&!agent?.dataFailure&&age>=0&&age<300000
 const checked=active&&!stale&&agent?.riskBlock!==undefined
 const entry=log.data?.day===day?log.data:undefined
 function download(){
  const url=URL.createObjectURL(new Blob([JSON.stringify(entry,null,2)],{type:'application/json'}))
  const link=document.createElement('a')
  link.href=url
  link.download='tradex-paper-'+day+'.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
 }
 return <>
  {active&&agent?.notice&&<p role="alert" className="notice">{agent.notice}</p>}
  {active&&agent?.source==='Yahoo Finance'&&<p>Yahoo Finance may be delayed. Paper fills only.</p>}
  <div className="agent-signals">
   <Signal name="Dhan connection" tone={connected?'ok':'bad'} text={connected?'Token active':expired?'Token expired':token?.status||'Not connected'}/>
   <Signal name="Market data" tone={fresh?'ok':agent?.dataFailure&&active?'bad':'wait'}
    text={fresh?agent.source==='Yahoo Finance'?'Yahoo Finance (may lag)':'Recent Dhan candles':agent?.dataFailure&&active?'Missing or stale':active?'Waiting for candles':!connected?'Waiting for Dhan':'Not fetching'}/>
   <Signal name="AI engine" tone={agent?.riskBlock==='Analysis disabled in Profile'&&checked?'bad':active&&agent.advisor&&agent.advisor!=='Local technical'?'ok':'wait'}
    text={agent?.riskBlock==='Analysis disabled in Profile'&&checked?'Analysis disabled':agent?.advisor?'Last review: '+agent.advisor:'Local analysis · review pending'}/>
   <Signal name="Risk controls" tone={!checked?'wait':agent.riskBlock?'bad':'ok'}
    text={!checked?'Not checked':agent.riskBlock||'Profile checks passed'}/>
  </div>
  {active&&agent?.trends&&Object.keys(agent.trends).length>0&&<p>Advisory trends · {Object.entries(agent.trends).map(([symbol,trend])=>symbol+' '+trend).join(' · ')}</p>}
  {token?.expires&&<small>Token expiry {new Date(token.expires).toLocaleString('en-IN',ist)} IST · {connected&&token.web?'Web renewal eligible':'Check renewal eligibility'}</small>}
  <p>Next execution · {!active?'Disabled':stale?'Worker overdue':agent.status==='Blocked'?'Blocked · retry pending':agent.status==='Awaiting approval'?'Waiting for approval':agent.detail?.startsWith('Next candle')?agent.detail:'09:15 IST on trading days, then every five minutes'}</p>
  {agent&&session&&<div className="agent-signals">
   <div><small>Paper capital</small><b>{money(+session.config.capital + +session.stats.net)}</b></div>
   <div><small>Today’s realized P&amp;L</small><b>{money(session.daily.day===today()?+session.daily.net:0)}</b></div>
   <div><small>Open positions</small><b>{session.position?1:0}</b></div>
   <div><small>Entries today</small><b>{session.daily.day===today()?session.daily.count:0}</b></div>
  </div>}
  <details className="agent-log">
   <summary>Decision log &amp; JSON export</summary>
   <a href="#/paper-logs">Open filterable paper logs</a>
   <p>Events by recording date (IST). Review symbols and simulated amounts before sharing.</p>
   <div className="controls">
    <input aria-label="Paper log date" type="date" value={day} max={today()} onChange={e=>setDay(e.target.value)}/>
    <button disabled={!day||log.isPending} onClick={()=>log.mutate(day)}>Load log</button>
    {!!entry?.events.length&&<button onClick={download}>Download JSON</button>}
   </div>
   {log.error&&<p role="alert">{log.error.message}</p>}
   {entry&&<p>{entry.events.length} events · loaded at {new Date(entry.loadedAt).toLocaleTimeString('en-IN',ist)} IST. Showing the latest 20. Load again for newer events.</p>}
   {entry?.events.slice(-20).reverse().map((row:Row,i:number)=><p key={i}>
    <small>{row.at.slice(11,19)} IST</small> <b>{row.stage} {row.symbol} {row.decision}</b> · {row.reason}
   </p>)}
  </details>
 </>
}
