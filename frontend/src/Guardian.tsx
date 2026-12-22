import {useState} from 'react'
import type {Row} from './services/api'
import {Table,money} from './components'
import {useGuardian,useGuardianHistory} from './hooks/useGuardian'

import {Journey} from './Timeline'
import { useControls } from './controls'

type Send=(body:Row)=>void

function Report({a}:{a:Row}){
 return <section>
 <div className="controls"><strong>{a.recommendation}</strong>{a.source} · confidence {Math.round(a.confidence*100)}% · {a.at}</div>
 {a.warning&&<div className="notice">{a.warning}</div>}
 <p>{a.reasoning}</p><p>{a.risk}</p>
 <p>Suggested sell {money(a.sellPrice)} ({a.targetPct}%) · cutoff {money(a.cutoff)} · estimated net {money(a.expectedNet)} for {a.quantity} shares · observed {a.observed}</p>
 </section>
}

function Controls({r,send,busy}:{r:Row,send:Send,busy:boolean}){
 const [selling,set]=useState(false)
 const q=r.settings
 const a=r.approval
 const {canSell}=useControls()
 const command=(body:Row)=>send({...body,position:r.id,version:r.version})
 if(a)return <div role="alert" className="notice">
 <b>Loss approval required · {a.reason}</b>
 <p>Paper sale of {a.quantity} × {r.symbol} at {money(a.limit)} limit. Estimated fees {money(a.fees)} · net {money(a.net)}. Approval expires two minutes after {a.created}. Reject to clear an expired request.</p>
 <div className="controls">
 <button title="Approve only the displayed simulated sale terms. Dhan remains unchanged." disabled={busy||!canSell||!!r.blocked} onClick={()=>command({action:'approve',approval:a.id})}>Approve loss exit</button>
 <button disabled={busy} onClick={()=>command({action:'reject',approval:a.id})}>Reject loss exit</button>
 </div></div>
 return <>
 <details><summary className="cursor-pointer">Purchase reason, targets and automation</summary>
 <form onSubmit={e=>{
   e.preventDefault()
   const f=new FormData(e.currentTarget)
   const rules:Row=Object.fromEntries(f)
   for(const k of ['target','percent','quantity','cutoff','trail'])if(!rules[k])rules[k]=null
   rules.auto=f.has('auto')
   command({action:'save',rules})
 }}>
 <label>Purchase reason <input className="w-full" name="reason" defaultValue={q.reason} maxLength={1000} placeholder={r.reason||'Add your original thesis'}/></label>
 <div className="controls mt-3">
 {Object.entries({target:'Target ₹',percent:'Profit %',cutoff:'Cutoff ₹',trail:'Trail %',quantity:'Shares',interval:'Analysis interval (min)'}).map(([key,title])=>
 <label key={key}>{title} <input title={key==='trail'?'Percentage below the highest observed price.':key==='cutoff'?'Downside exit threshold in rupees.':key==='interval'?'Minutes between automatic analysis checks.':title} name={key} className="w-24" type="number" defaultValue={q[key]??''}
 min={key==='interval'?0:key==='quantity'?1:key==='target'?0.05:0.01} step={key==='interval'||key==='quantity'?1:key==='target'?0.05:0.01}
 placeholder={key==='quantity'?'All':''}/></label>)}
 <label><input type="checkbox" name="auto" defaultChecked={q.auto}/> Enable auto exit</label>
 <button disabled={busy}>Save settings</button></div>
 <p>Use price or percentage. Scheduled analysis accepts 0 (off) or 5–1440 minutes. Auto exit is one-shot. A triggered loss still requires approval.</p>
 {r.wallet&&<p>Enabling Guardian replaces the default replay exits. Disabling it leaves exits manual.</p>}
 </form></details>
 <button className="mt-3" disabled={busy||!canSell||!!r.blocked} onClick={()=>set(!selling)}>{selling?'Cancel':'Sell manually'}</button>
 {selling&&<form className="controls mt-3" onSubmit={e=>{
   e.preventDefault()
   const f=new FormData(e.currentTarget)
   command({action:'sell',quantity:Number(f.get('quantity')),limit:f.get('limit')})
 }}>
 <label>Shares <input required name="quantity" type="number" min={1} max={r.available} defaultValue={1}/></label>
 <label>Minimum sell ₹ <input required name="limit" type="number" min=".05" step=".05" max={r.price} placeholder="Limit ≤ mark"/></label>
 <button disabled={busy||!canSell||!!r.blocked}>Submit paper limit</button>
 <p>Simulated fill at the specified limit. A price above the current mark requires a target rule.</p>
 </form>}
 </>
}

export function Guardian({book,rows,account,exits=[]}:{book:string,rows:Row[],account:Row,exits?:Row[]}){
 const {ai_analysis}=useControls()
 const action=useGuardian()
 const [history,show]=useState('')
 const log=useGuardianHistory(history)
 const items=rows.filter(r=>r.book===book)
 return <>
 <div className="controls"><strong>M5 · Position Guardian</strong>
 <button disabled={!ai_analysis||action.isPending||!rows.length} onClick={()=>action.mutate({action:'all'})}>Analyse all</button>
 {action.isPending&&'Working…'}</div>
 <p>All exits are simulated. Dhan quantities and orders remain unchanged. Prices are snapshots. Model suggestions never set exit rules.</p>
 {action.error?<div role="alert" className="notice">{action.error.message}</div>:action.data&&<div role="status" className="notice">{action.data.message}</div>}
 {!items.length&&<section>No long {book.toLowerCase()} to monitor. {book==='Positions'?'A DEMO buy in Trading will appear here.':'Connect Dhan to sync your holdings.'}</section>}
 {items.map(r=><section key={r.id}>
 <div className="controls"><strong>{r.symbol}</strong><Journey symbol={r.symbol} trace={r.id}/>{r.wallet?'PAPER · '+r.wallet:'Dhan import · simulated exits'} · {r.source} · {r.exchange} · {r.securityId||'—'} · India / IST
 <span className={Number(r.pnl)<0?'loss':'gain'}>Gross P&L {money(r.pnl)}</span>
 <button className="ml-auto" disabled={!ai_analysis||action.isPending} onClick={()=>action.mutate({action:'analyse',position:r.id})}>Analyse now</button>
 <button onClick={()=>show(history===r.id?'':r.id)}>View position history</button></div>
 <p>{r.quantity} shares at {money(r.average)} · Mark {money(r.price)} · {r.observed||'Time unavailable'} · Paper available {r.available}</p>
 <p>{r.wallet?'Purchased':'Latest matched buy'} {r.purchased||'Unknown'} · {r.strategy||'Strategy unknown'} · {r.settings.reason||r.reason||'No purchase reason recorded'}</p>
 {r.original&&<details><summary>Original analysis</summary>{r.original}</details>}
 {r.terms&&<p>Est. break-even {money(r.terms.breakEven)} · {r.terms.bps} bps each side + {money(r.terms.fixed)} fixed · ₹0.05 paper tick</p>}
 <p>Auto exit {r.settings.auto?'on':'off'} · Target {r.settings.percent?r.settings.percent+'%':money(r.settings.target)} · Cutoff {money(r.settings.cutoff)} · Trail {r.settings.trail?r.settings.trail+'%':'—'} · {r.status}</p>
 {r.blocked&&<div className="notice">{r.blocked}</div>}
 {!!r.pending.length&&<><h3>Pending Dhan sells</h3><Table rows={r.pending}/></>}
 {r.analysis&&<Report a={r.analysis}/>}
 <Controls key={r.version} r={r} busy={action.isPending} send={action.mutate}/>
 </section>)}
 {!!exits.length&&<section aria-live="polite"><h3>Recent exit activity · all books</h3>
 {exits.map((e,i)=><div className="controls" key={i}>
 <button onClick={()=>show(e.trace)}>{e.symbol}</button> {e.module && <strong>{e.module}</strong>} {e.at} · {e.action} {e.status} · {e.quantity||e.filled||0} shares
 {e.pnl!=null&&<span className={Number(e.pnl)<0?'loss':'gain'}>Net {money(e.pnl)}</span>}
 </div>)}</section>}
 {history&&<section><div className="controls">Guardian history <button onClick={()=>show('')}>Close</button></div>
 {log.isLoading?'Loading…':log.error?.message||(!log.data?.rows.length?'No activity yet':log.data.rows.map((e:Row,i:number)=>
 <div key={i}><p>{e.module && <strong>{e.module}</strong>} {e.at} · {e.symbol} · {e.action} {e.pnl&&money(e.pnl)}</p>{e.report&&<Report a={e.report}/>}</div>))}</section>}
 <h3>Dhan {book.toLowerCase()} · read only</h3><Table rows={account[book]}/>
 </>
}
