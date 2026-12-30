import {useManual} from '../hooks/useManual'
import {useState} from 'react'
import {useMutation} from '@tanstack/react-query'
import {api,type Row} from '../services/api'
import {money} from '../components'

const defaults={mode:'PAPER',execution:'Manual',strategy:'EMA',watchlist:['DEMO'],capital:100000,
 allocation:25000,loss:500,dailyLimit:1500,limit:4,slippage:5,minScore:60,trailing:true,requireApproval:true}
const labels:Record<string,string>={capital:'Starting capital ₹',allocation:'Max exposure ₹',loss:'Risk per trade ₹',
 dailyLimit:'Max daily loss ₹',limit:'Daily entries',minScore:'Minimum score',slippage:'Slippage per side (bps)'}

export function Curve({rows}:{rows:Row[]}){
 const values=[0,...rows.map(r=>Number(r.net))]
 const lo=Math.min(...values), hi=Math.max(...values)
 const points=values.map((v,i)=>[i*300/Math.max(1,rows.length),52-(v-lo)*46/(hi-lo||1)])
 return <svg className="cc-curve" viewBox="0 0 310 60" role="img" aria-label="Cumulative net profit by completed trade">
  <path d={'M0 '+points[0][1]+' H300'} stroke="#38445a" strokeDasharray="4 5"/>
  <polyline fill="none" stroke="#f6c342" strokeWidth="2" points={points.join(' ')}/>
  {points.map(([x,y],i)=><circle key={i} cx={x} cy={y} r="3" fill="#ffd97a"><title>Trade {i} · {money(values[i])}</title></circle>)}
 </svg>
}

export function Setup({start,busy,config,locked}:{start:(v:Row)=>void,busy:boolean,config?:Row,locked:boolean}){
 const [cfg,update]=useState<Row>(config?{...config,replayEnd:undefined,mode:'PAPER'}:defaults)
 const [symbols,type]=useState(cfg.watchlist.join(', '))
 const [consent,sign]=useState('')
 const rules=useManual({queryKey:['rules'],queryFn:()=>api('strategies')})
 const replay=useMutation({mutationFn:(body:Row)=>api('command/backtest',body)})
 const set=(k:string,v:unknown)=>{update({...cfg,[k]:v});sign('');replay.reset()}
 const payload={...cfg,watchlist:symbols.toUpperCase().split(/[,\s]+/).filter(Boolean)}
 const live=cfg.mode==='LIVE'
 const result=replay.data
 return <section>
 <div className="cc-form">
  <label>Market &amp; execution<select value={cfg.mode} onChange={e=>set('mode',e.target.value)}><option>PAPER</option><option>LIVE</option></select></label>
  <label>Session policy<select value={cfg.execution} onChange={e=>set('execution',e.target.value)}><option>Manual</option><option>Automatic</option></select></label>
  <label>Strategy<select value={cfg.strategy} onChange={e=>set('strategy',e.target.value)}>{Object.keys(rules.data||{EMA:''}).map(k=><option key={k}>{k}</option>)}</select></label>
  <label>Watchlist<input value={symbols} onChange={e=>{type(e.target.value);sign('');replay.reset()}}/></label>
  {Object.entries(labels).map(([k,label])=><label key={k}>{label}<input type="number" step="any" value={cfg[k]} onChange={e=>set(k,e.target.value)}/></label>)}
 </div>
 <div className="controls">
  {!live&&<button disabled={locked||busy||payload.watchlist.includes('DEMO')} onClick={()=>start({action:'Autopilot',config:{...payload,execution:'Automatic'}})}>Schedule automatic paper session</button>}
  <label><input type="checkbox" checked={cfg.trailing} onChange={e=>set('trailing',e.target.checked)}/> Trail stop</label>
  <label><input type="checkbox" checked={cfg.requireApproval} onChange={e=>set('requireApproval',e.target.checked)}/> Require purchase approval</label>
 </div>
 <p>Use DEMO alone for synthetic replay or up to 12 comma-separated NSE symbols with Dhan. One long position at a time. Manual mode requires approval on both sides. Loss approvals always apply. Automatic entries require purchase approval to be off both here and in Trading / Automation for this wallet.</p>
 {live&&<div className="notice">Real money · Intraday IOC limit orders. Monitor Dhan directly for unresolved orders. Loss exits can remain open awaiting approval. Type AUTHORIZE DHAN LIVE
  <input aria-label="Live authorization" value={consent} onChange={e=>sign(e.target.value)}/></div>}
 <div className="controls">
  <button className="cc-primary" disabled={locked||busy||(live&&consent!=='AUTHORIZE DHAN LIVE')} onClick={()=>{start({action:'Start',config:payload,authorization:consent});sign('')}}>Start {live?'live':'paper'} session</button>
  <button disabled={replay.isPending} onClick={()=>replay.mutate(payload)}>{replay.isPending?'Testing…':'Run backtest'}</button>
 </div>
 {replay.error?.message}
 {result&&<div><h3>Backtest · {result.trades.length} trades · {result.wins} wins</h3>
 Net {money(result.net)} · Estimated costs {money(result.fees)} · Max closed drawdown {money(result.maxDrawdown)}
 <Curve rows={result.trades}/>
 <small>Recent history after warm-up · Next open with adverse slippage · Assumes all approvals</small>
 <details><summary>Simulated trades</summary>{result.trades.map((r:Row)=><p key={r.time}>{r.symbol} × {r.quantity} · {money(r.entry)} → {money(r.exit)} · {r.reason} · {money(r.pnl)}</p>)}</details>
 </div>}
 </section>
}
