import {useState} from 'react'
import {useMutation} from '@tanstack/react-query'
import {api,type Row} from '../services/api'

const ist={timeZone:'Asia/Kolkata'}
const today=()=>new Date().toLocaleDateString('sv-SE',ist)
const time=(stamp:number)=>new Date(stamp*1000).toLocaleString('en-IN',{...ist,hour12:false})
const isError=(r:Row)=>r.outcome==='error'||r.stage==='Blocked'

export function PaperLogs(){
 const [day,setDay]=useState(today)
 const [symbol,setSymbol]=useState('')
 const [stage,setStage]=useState('')
 const [strategy,setStrategy]=useState('')
 const [errors,setErrors]=useState(false)
 const [limit,setLimit]=useState(60)
 const log=useMutation({mutationFn:(date:string)=>api('command/paper-log?day='+date)})
 const data=log.data?.day===day?log.data:undefined
 const events:Row[]=data?.events??[]
 const stock=symbol.trim().toUpperCase()
 const rows=events.filter(r=>(!stage||r.stage===stage)&&(!strategy||r.strategy===strategy)&&
   (!errors||isError(r))&&(!stock||[r.symbol,...(r.symbols??r.watchlist??r.config?.watchlist??[])]
     .some(s=>s?.toUpperCase().includes(stock)))).reverse()
 const options=(key:string)=>[...new Set(events.map(r=>r[key]).filter(Boolean))].sort().map(v=><option key={v}>{v}</option>)
 function download(){
  const content={...data,filters:{day,stock,stage,strategy,errors},events:[...rows].reverse()}
  const url=URL.createObjectURL(new Blob([JSON.stringify(content,null,2)],{type:'application/json'}))
  const a=document.createElement('a')
  a.href=url
  a.download='paper-log-'+day+'.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
 }
 return <section className="paper-log">
  <h2>Paper logs</h2>
  <p>Choose an IST recording date. Load again for the latest events.</p>
  <div className="controls">
   <label>Date <input type="date" value={day} max={today()} onChange={e=>{setDay(e.target.value);setStage('');setStrategy('');setLimit(60)}}/></label>
   <button disabled={!day||log.isPending} onClick={()=>log.mutate(day)}>Load log</button>
   <label>Stock <input placeholder="All symbols" value={symbol} onChange={e=>setSymbol(e.target.value)}/></label>
   <label>Stage <select value={stage} onChange={e=>setStage(e.target.value)}><option value="">All stages</option>{options('stage')}</select></label>
   <label>Strategy <select value={strategy} onChange={e=>setStrategy(e.target.value)}><option value="">All strategies</option>{options('strategy')}</select></label>
   <label><input type="checkbox" checked={errors} onChange={e=>setErrors(e.target.checked)}/> Errors and blockers only</label>
  </div>
  {log.error&&<p role="alert">{log.error.message}</p>}
  {data&&<div className="controls"><p>{rows.length} of {events.length} events · latest first</p>
   <button disabled={!rows.length} onClick={download}>Download filtered JSON</button></div>}
  {rows.slice(0,limit).map((r,i)=><details key={r.at+i}>
   <summary><time>{r.at.slice(11,19)} IST</time> <b className={isError(r)?'loss':''}>{r.stage}</b> {r.symbol} {r.side||r.decision} · {r.reason}</summary>
   <p>{r.provider} · {r.strategy} {r.candle? '· Candle '+time(r.candle)+' IST':''}</p>
   <pre>{JSON.stringify(r,null,2)}</pre>
  </details>)}
  {rows.length>limit&&<button onClick={()=>setLimit(limit+60)}>Show more</button>}
 </section>
}
