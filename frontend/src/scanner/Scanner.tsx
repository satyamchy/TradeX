import {useState} from 'react'
import {useScanner,useSearch} from '../hooks/useScanner'
import type {Row} from '../services/api'
import {Results} from './Results'
import { useControls } from '../controls'
import './scanner.css'

type Desk=ReturnType<typeof useScanner>
const ranges:Record<string,string>={
 minPrice:'Min price ₹',maxPrice:'Max price ₹',minVolume:'Relative vol ×',minTurnover:'Turnover ₹',
 minRsi:'Min RSI',maxRsi:'Max RSI',minChange:'Min change %',maxChange:'Max change %',
 minScore:'Min score',limit:'Top stocks'
}

const hints:Record<string,string>={
 minPrice:'Close must be above this price.',maxPrice:'Close may equal this cap. Leave blank for no cap.',
 minVolume:'Volume must exceed this multiple of the same-time average.',
 minTurnover:'Minimum session turnover in rupees, estimated from bar closes and volume.',
 minRsi:'Momentum requires RSI at or above this level.',maxRsi:'Momentum excludes RSI above this level.',
 minChange:'Minimum daily gain for momentum. Negative values allow declines.',
 maxChange:'Maximum daily gain for momentum.',minScore:'Minimum weighted fit out of 100.',
 limit:'Keep the best 1 to 50 ranked matches. Manual picks are separate.'
}

function Search({config:q,update}:{config:Row,update:(r:Row)=>void}){
 const [term,type]=useState('')
 const found=useSearch(term)
 const add=(name:string)=>{
   update({symbols:[...new Set([...q.symbols,name])],
     mode:q.mode==='AUTOMATIC'&&q.universe!=='Watchlist'?'HYBRID':q.mode})
   type('')
 }
 return <div>
 <div className="controls">
 <input placeholder="Search company or NSE symbol" value={term} onChange={e=>type(e.target.value)} size={32}/><button disabled={!term.trim()||found.isFetching} onClick={()=>found.refetch({cancelRefetch:false})}>Search</button>
 {/^[a-z0-9&.-]{1,24}$/i.test(term.trim())&&<button onClick={()=>add(term.trim().toUpperCase())}>Add exact symbol</button>}
 {q.symbols.map((s:string)=><button key={s} onClick={()=>update({symbols:q.symbols.filter((x:string)=>x!==s)})}>{s} ×</button>)}
 </div>
 {term&&<div className="suggest">{found.isFetching?'Searching…':found.error?.message||found.data?.rows.map((r:Row)=>
 <button key={r.symbol} onClick={()=>add(r.symbol)}>{r.symbol} · {r.company}</button>)}</div>}
 </div>
}

function Configure({desk:d}:{desk:Desk}){
 const {ai_analysis}=useControls()
 const [q,set]=useState<Row>(d.defaults)
 const [name,rename]=useState('')
 const update=(r:Row)=>{
   if(r.horizon){
     const trend=r.horizon==='SWING'?25:35
     r.minutes=r.horizon==='INTRADAY'?5:15
     r.weights=r.horizon==='INTRADAY'?d.defaults.weights:{...d.defaults.weights,volume:10,momentum:45-trend,trend}
   }
   if(r.horizon || 'news' in r || 'marketLeaders' in r){
     const weights={...(r.weights??q.weights)}
     for(const [key,method] of [['news','news'],['market','marketLeaders']]){
       if(!r.horizon && !(method in r))continue
       const available=(weights.breakout??0)+(weights[key]??0)
       weights[key]=(r[method]??q[method])?Math.min(5,available):0
       weights.breakout=available-weights[key]
     }
     r.weights=weights
   }
   set({...q,...r})
 }
 const select=(key:string,title:string,options:(string|number)[])=>
 <label>{title}<select value={q[key]} onChange={e=>update({[key]:key==='minutes'?+e.target.value:e.target.value})}>
 {options.map(v=><option key={v}>{v}</option>)}</select></label>
 const toggle=(key:string,title:string)=><label className="check"><input type="checkbox" checked={!!q[key]} onChange={e=>update({[key]:e.target.checked})}/> {title}</label>
 return <section>
 <div className="controls">
 {select('mode','Selection',['AUTOMATIC','MANUAL','HYBRID'])}
 {q.mode!=='MANUAL'&&select('universe','Universe',d.universes)}
 {select('provider','Data source',['AUTO','DHAN','YAHOO_FINANCE','Yahoo','Dhan'])}
 {select('minutes','Minutes',[5,15])}
 {select('horizon','Research horizon',['INTRADAY','SWING','SHORT_TERM'])}
 <label>Saved profiles<select value="" onChange={e=>{if(e.target.value){set({...d.defaults,...d.profiles[e.target.value]});rename(e.target.value)}}}>
 <option value="">Load profile…</option>{Object.keys(d.profiles).map(k=><option key={k}>{k}</option>)}</select></label>
 </div>
 <details><summary>Discovery methods, paper capital and scheduling</summary>
 <div className="controls">
 {toggle('news','News and events')}{toggle('marketLeaders','Market and sector leaders')}
 {toggle('openingRange','15-minute opening breakout')}{toggle('retest','Breakout retest')}
 <label>Sector contains<input value={q.sector??''} onChange={e=>update({sector:e.target.value})}/></label>
 {select('analysisMode','M2 review',['STRATEGY_ONLY','AI_ASSISTED','DIRECT_STRATEGY'])}
 <label>Daily scan IST<input type="time" min="09:15" max="15:30" value={q.scheduleAt??''} onChange={e=>update({scheduleAt:e.target.value||null})}/></label>
 </div>
 <p>Save a named profile to schedule it on NSE trading days. Clear the time and save again to stop. AI review sends shortlisted market evidence and headlines to your configured provider. Direct mode falls back to technical review without a validated signal.</p>
 <div className="fields">{Object.entries({allocationPct:'Free cash %',capitalLimit:'Total capital cap (INR)',reserved:'Reserve (INR)',maxSpreadPct:'Max spread % (Dhan)',minEps:'Min EPS (Dhan)',minQuantity:'Minimum shares',lotSize:'Lot size',p1:'P1 minimum',p2:'P2 minimum'}).map(([k,label])=>
 <label key={k}>{label}<input type="number" min={k==='minEps'?undefined:0} value={q[k]??''} onChange={e=>update({[k]:e.target.value===''?null:+e.target.value})}/></label>)}</div>
 <p>Optional Dhan filters request depth and company information. Missing values fail automatic filters. Positive EPS earns fundamental points. Preliminary NSE paper wallet estimate only. M3 validates account risk. Swing (2-7 days) and short term (1-4 weeks) require price above the mean close of the last 5 and 10 completed sessions respectively for automatic selection.</p></details>
 <Search config={q} update={update}/>
 <p>{q.mode==='MANUAL'?'Manual picks bypass filters. Affordability, freshness and valid data are still required.':q.mode==='HYBRID'?'Manual picks are added to the ranked shortlist.':'Automatic mode ranks qualifying stocks only.'} Save a profile to reuse its watchlist.</p>
 <div className="controls">{toggle('momentum','Momentum')}{toggle('unusual','Unusual volume')}
 {toggle('longTrend','EMA 50 > 200')}{toggle('breakout','Breakout')}
 {q.momentum&&<>{toggle('aboveVwap','Above VWAP')}{toggle('bullish','EMA 9 > 21')}{toggle('strongSector','Strong sector when available')}</>}</div>
 <p>Match any enabled strategy plus the common filters. Breakout requires a close above both 20-bar resistance and the previous session high. EMA comparisons use completed bars. EMA 50 &gt; 200 needs at least 200 bars.</p>
 <details><summary>Help with discovery</summary><p>Choose a universe or add symbols. News and sector leaders run alongside technical filters. Open any symbol to review evidence, warnings and failed checks. P1 has the highest score. M2 reviews evidence before any account decision.</p></details>
 <p>Scores and reasons come from scanner rules. No LLM is used to rank stocks.</p>
 <div className="fields">{Object.entries(ranges).map(([key,title])=><label key={key}>{title}
 <input type="number" step="any" aria-label={title} title={hints[key]} placeholder="Unlimited" value={q[key]??''} onChange={e=>update({[key]:e.target.value===''?null:+e.target.value})}/><small>{hints[key]}</small></label>)}</div>
 <details><summary>Ranking weights · total must equal 100</summary>
 <div className="fields">{Object.keys({news:0,market:0,fundamentals:0,...q.weights}).map(k=><label key={k}>{k}<input type="number" min="0" max="100" value={q.weights[k]??0}
 onChange={e=>update({weights:{...q.weights,[k]:+e.target.value}})}/></label>)}</div>
 <p>Score measures profile fit. Volume reaches full points at 3×, momentum at +3%, EMA spread at one ATR and turnover at ₹10 crore. Breakout requires a close above prior high and resistance. Sector and relative performance cap at +2 percentage points. Missing comparisons score zero.</p></details>
 <div className="controls">
 <label className="check"><input type="checkbox" disabled={!ai_analysis} checked={ai_analysis&&q.forward>0} onChange={e=>update({forward:e.target.checked?Math.min(3,q.limit):0})}/> Auto-forward top matches</label>
 {ai_analysis&&q.forward>0&&<input title="Send up to five qualified matches for the selected M2 review." aria-label="Forward count" type="number" min={1} max={Math.min(5,q.limit)} value={q.forward} onChange={e=>update({forward:+e.target.value})}/>}
 <input placeholder="Profile name" value={name} onChange={e=>rename(e.target.value)}/>
 <button disabled={!name.trim()||d.pending} onClick={()=>d.save(name.trim(),q)}>Save profile</button>
 <button onClick={()=>{set(d.defaults);rename('')}}>Reset filters</button></div>
 <div className="controls"><button className="primary" disabled={d.busy||d.pending} onClick={()=>d.run(q)}>Run scanner</button>
 {d.busy&&<button onClick={d.stop} disabled={d.pending}>Stop scanner</button>}
 <button onClick={d.refresh}>Refresh results</button>
 <small>Completed candles · data may be delayed · local Module 2 research only · no orders</small></div>
 </section>
}

export default function Scanner({live}:{live?:Row}){
 const {ai_analysis}=useControls()
 const d=useScanner(live)
 const s=d.current
 return <div className="scanner">
 {d.error&&<div className="notice">{d.error.message}</div>}
 {d.defaults&&d.universes?<Configure desk={d}/>:<button disabled={d.pending} onClick={d.refresh}>Fetch scanner settings</button>}
 {d.message&&<div role="status" className="notice">{d.message}</div>}
 <div className="controls"><h3>Scan history · IST</h3>
 <select value={s?.id||''} onChange={e=>d.choose(e.target.value)}>
 {s&&!d.history.some((r:Row)=>r.id===s.id)&&<option value={s.id}>{s.stage}</option>}
 {d.history.map((r:Row)=><option key={r.id} value={r.id}>{r.started.slice(0,19)} · {r.config.mode} · {r.status}</option>)}</select></div>
 {s&&<section aria-live="polite">
 <div className="controls"><strong>{s.stage} · {s.progress}%</strong>{s.provider||s.config.provider} · {s.config.minutes}m · {s.membership} · {s.elapsed}s</div>
 <progress value={s.progress} max="100"/>
 <p>{s.processed} / {s.total} processed · {s.successful} usable · {s.failures} failed · {s.calls} batch calls · {s.retries} retries · {s.selected} selected · {s.forwarded} analysed</p>
 {s.note&&<p>{s.note}</p>}
 {s.benchmark===false&&<p>Nifty comparison unavailable. Relative and sector points are zero.</p>}
 {s.error&&<div className="notice">{s.error}</div>}
 {s.status==='NO_MATCHES'&&<p>No stocks meet this profile. Inspect all rows below for failed conditions.</p>}
 <details><summary>Execution stages and rejection counts</summary>
 <p>{s.events.join(' → ')}</p>{Object.entries(s.reasons||{}).map(([k,v])=><div key={k}>{k} · {String(v)}</div>)}
 <pre>{JSON.stringify(s.config,null,2)}</pre></details>
 </section>}
 {s&&s.status!=='RUNNING'&&d.rows.length>0&&<Results key={s.id} scan={s} rows={d.rows} send={d.forward} pending={!ai_analysis||d.pending}/>}
 </div>
}

