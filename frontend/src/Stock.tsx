import {createContext,useContext,useState} from 'react'
import {useSearch} from './hooks/useScanner'
import {useMarket,useWatch} from './hooks/useMarket'
import {Chart} from './Chart'
import {Table,Metrics,money} from './components'
import type {Row} from './services/api'

export type Instrument={symbol:string,minutes:number,source:string,scan?:string,trace?:string,rule?:string,journey?:string}
export const Stock=createContext<{stock:Instrument,open:(url:string,patch?:Partial<Instrument>)=>void}|null>(null)
export function OpenStock({symbol,scan,minutes,source}:{symbol:string,scan?:string,minutes?:number,source?:string}){
 const ctx=useContext(Stock)
 return ctx?<button onClick={()=>ctx.open('/stock',{symbol,scan,journey:scan||crypto.randomUUID().replaceAll('-',''),minutes:minutes||ctx.stock.minutes,source:source||'AUTO',trace:undefined})}>Open {symbol}</button>:null
}
export function Search(){
 const {open}=useContext(Stock)!
 const [term,set]=useState('')
 const found=useSearch(term)
 function pick(symbol:string){
   open('/stock',{symbol,journey:crypto.randomUUID().replaceAll('-',''),source:symbol==='DEMO'?'Synthetic':'AUTO',scan:undefined,trace:undefined})
   set('')
 }
 const exact=term.trim().toUpperCase()
 return <form className="stockSearch" onSubmit={e=>{e.preventDefault();if(exact)found.refetch({cancelRefetch:false})}}>
  <input aria-label="Find stock" placeholder="Search company or NSE symbol" value={term} onChange={e=>set(e.target.value)} onKeyDown={e=>{if(e.key==='Escape')set('')}}/>
  {exact&&<section><button disabled={found.isFetching}>Search</button><button type="button" onClick={()=>set('')}>Close</button>
    {found.isFetching?' Searching…':found.error?.message||found.data?.rows?.map((r:Row)=><button type="button" key={r.symbol} onClick={()=>pick(r.symbol)}>{r.symbol} · {r.company}</button>)}
    {/^[A-Z0-9&.-]{1,24}$/.test(exact)&&<button type="button" onClick={()=>pick(exact)}>Open exact symbol · {exact}</button>}</section>}
 </form>
}
export function Overview({desk,technical=false}:{desk:Row,technical?:boolean}){
 const {stock:{symbol,minutes,source,journey},open}=useContext(Stock)!
 const [overlay,set]=useState('fast slow')
 const q=useMarket({symbol,minutes,journey,source})
 const {quotes}=useWatch(symbol==='DEMO'||source==='YAHOO_FINANCE'?[]:[symbol],source)
 const bars:Row[]=q.data?.bars||[]
 const latest=bars.at(-1)
 const positions=(desk.guardian||[]).filter((r:Row)=>r.symbol===symbol)
 return <>
 <div className="controls stockActions">
 <button disabled={q.isFetching} onClick={()=>q.refetch({cancelRefetch:false})}>{q.data?'Refresh candles':'Fetch candles'}</button>
 {symbol!=='DEMO'&&source!=='YAHOO_FINANCE'&&<button disabled={quotes.isFetching} onClick={()=>quotes.refetch({cancelRefetch:false})}>Fetch Dhan quote</button>}
 <small>{q.data?.source} {q.data?.fetchedAt} {q.data?.resampled&&'· Resampled'} {quotes.data?.fetchedAt&&'· Dhan quote '+quotes.data.fetchedAt}</small>
 <button onClick={()=>open('/trading')}>Review manual order</button><button onClick={()=>open('/automation')}>Configure automation</button>
 <select aria-label="Overlay" value={overlay} onChange={e=>set(e.target.value)}><option value="fast slow">EMA 9/21</option><option value="upper sma lower">Bollinger bands</option><option value="vwap">VWAP</option><option value="supertrend">Supertrend</option></select></div>
 {positions.map((r:Row)=><button key={r.id} onClick={()=>open('/'+r.book.toLowerCase(),{trace:r.id})}>{r.book} · {r.quantity} shares · {money(r.pnl)}</button>)}
 {quotes.data?.rows?.length>0&&<Table rows={quotes.data?.rows}/>}
 {quotes.error&&<p>Quote unavailable · {quotes.error.message}</p>}
 {q.error?<div className="notice">{q.error.message}</div>:!latest?<p>{q.isLoading?'Loading candles…':'Fetch candles to view the chart'}</p>:<>
 <section><div className="controls"><b>{symbol} · {q.data?.source}</b>Last candle · {new Date(latest.time*1000).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST
 {Date.now()/1000-latest.time>minutes*60+120&&<strong>Historical</strong>} {source==='YAHOO_FINANCE'&&'Research only · NSE paper execution uses Dhan'}</div>
 <Chart volume bars={bars} lines={overlay.split(' ')}/></section>
 <h3>{technical?'Technical indicators · completed bars':'Historical OHLCV'}</h3>
 <Table rows={bars.slice().reverse().map(b=>({at:new Date(b.time*1000).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'}),...(technical?{emaFast:b.fast,emaSlow:b.slow,rsi:b.rsi,vwap:b.vwap,atr:b.atr,supertrend:b.supertrend}:{open:b.open,high:b.high,low:b.low,close:b.close,volume:b.volume})}))}/></>}
 </>
}
export function Home({desk:d}:{desk:Row}){
 const {open}=useContext(Stock)!
 const approvals=(d.guardian||[]).filter((r:Row)=>r.approval)
 const events=Object.values<Row>(d.wallets).flatMap(s=>s.events||[]).filter(r=>r.module==='M3'||r.module==='M4').sort((a,b)=>b.at.localeCompare(a.at))
 return <>
 <Metrics values={{'Dhan available · read only':money(d.account.available),'Long positions & holdings':d.guardian?.length??0,'Pending exits':approvals.length}}/>
 <div className="walletGrid">{Object.entries<Row>(d.wallets).map(([name,s])=><section key={name}>
 <div className="controls"><strong>{name} · PAPER</strong>{s.mode} · {s.symbol}</div>
 <h2>{money(s.cash)}</h2>Paper cash · Realised {s.day||'this session'} {money(s.daily)} · Open {money(s.unrealized)}
 <p>{s.message}</p><button onClick={()=>open('/automation',{symbol:s.symbol,source:name==='DEMO'?'Synthetic':'AUTO',scan:undefined,trace:undefined})}>Manage {name}</button></section>)}</div>
 <h3>Recent signals and risk checks</h3><Table rows={events.slice(0,6)}/>
 </>
}