import {useManual} from './hooks/useManual'
import {Chart} from './Chart'
import {useContext} from 'react'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {Stock} from './Stock'
import {Journey} from './Timeline'
import {api,type Row} from './services/api'
import {Table} from './components'

import {Research} from './Agents'
export function Library({compare=false}:{compare?:boolean}){
 const {stock:{symbol,minutes,journey,source},open}=useContext(Stock)!
 const client=useQueryClient()
 const rules=useManual({queryKey:['rules'],queryFn:()=>api('strategies')})
 const flags=useManual({queryKey:['strategy-settings'],queryFn:()=>api('strategy-settings')})
 const toggle=useMutation({mutationFn:(body:Row)=>api('strategy-settings',body),onSuccess:data=>client.setQueryData(['strategy-settings'],data)})
 const run=useMutation({mutationFn:()=>api('compare',{symbol,minutes,journey,source})})
 const result=run.data
 return <>
 <section><b>Intraday · completed candles · 1, 5, 15 or 30 minutes</b>
 <p>Signals expire after one bar. Paper automation uses 5-minute bars, a configurable ATR stop and a target twice the stop distance. Disabling a strategy blocks new automated entries. Open positions retain their exit checks.</p>
 {rules.error?.message||flags.error?.message||toggle.error?.message||run.error?.message}
 {compare?<><p>Automatic selection is advisory. Uses the last seven calendar days and ₹1 per round trip. Sector and sentiment are excluded. Results are in-sample.</p>
 <button disabled={run.isPending} onClick={()=>run.mutate()}>{run.isPending?'Comparing…':'Compare enabled strategies'}</button></>:<button onClick={()=>open('/decisions')}>Configuration history</button>}</section>
 {compare&&<details><summary>AI-assisted selection · optional advisory review</summary><Research kind="strategy"/></details>}
 {compare?result&&<><section><strong>{result.selected}</strong> · {result.source} · {result.fetchedAt} {result.regime} · ATR {result.atrPercent}% · Volume spike {result.volumeSpike?'yes':'no'}
 <p>{result.reason}</p><Journey symbol={symbol} trace={result.correlation_id}/></section><Table rows={result.rows}/></>:
 <div className="walletGrid">{Object.entries(rules.data||{}).map(([name,desc])=><section key={name}>
 <div className="controls"><strong>{name} · revision {flags.data?.versions?.[name]??0}</strong><button disabled={!flags.data||toggle.isPending} onClick={()=>toggle.mutate({name,enabled:flags.data?.[name]===false})}>{flags.data?.[name]===false?'Enable':'Disable'}</button></div>
 <p>{desc}</p>
 <form className="controls" key={flags.data?.versions?.[name]??0} onSubmit={e=>{
   e.preventDefault()
   toggle.mutate({name,enabled:flags.data?.[name]!==false,atr:Number(new FormData(e.currentTarget).get('atr'))})
 }}>
 <label>Stop × ATR <input className="w-20" type="number" min=".5" max="4" step=".1" title="Multiply average true range by this value to set automated stop distance." name="atr" required defaultValue={flags.data?.atr?.[name]??1}/></label>
 <button disabled={toggle.isPending||!flags.data}>Save risk</button></form>
 <button onClick={()=>open('/strategies-and-signals',{rule:name})}>Evaluate</button> <button onClick={()=>open('/backtesting',{rule:name})}>Backtest</button></section>)}</div>}</>
}

export function Daily(){
 const {stock:{symbol,journey,source}}=useContext(Stock)!
 const run=useMutation({mutationFn:(horizon:string)=>api('horizon',{symbol,journey,horizon,source})})
 const r=run.data
 return <section><h3>Daily research · {symbol}</h3>
 <p>Uses completed daily candles from {source} through the previous session. Intraday paper execution stays separate. Longer-term results exclude fundamentals.</p>
 {symbol==='DEMO'?<p>Search for an NSE stock to load daily history.</p>:<div className="controls">
 <button disabled={run.isPending} onClick={()=>run.mutate('SWING')}>Swing · 20/50 sessions</button>
 <button disabled={run.isPending} onClick={()=>run.mutate('LONG_TERM')}>Long term · 50/200 sessions</button></div>}
 {run.isPending?'Loading daily bars…':run.error?.message}
 {r&&<><h3>{r.source} · {r.fetchedAt} · {r.horizon} · {r.asOf} · {r.sample} sessions</h3>
 <p>{r.quick}-day SMA {r.quickMean} · {r.trend} {r.slow}-day SMA {r.slowMean}. Close is {r.drawdownPct}% below the highest close over {r.slow} sessions.</p>
 <Journey symbol={symbol} trace={r.correlation_id}/><Chart bars={r.bars} volume/></>}
 </section>
}