import {useManual} from '../hooks/useManual'
import {useState} from 'react'
import {api,type Row} from '../services/api'
import {money} from '../components'
import './command.css'

function Timeline({item}:{item:Row}){
 return <details className="cc-timeline">
  <summary><b>{item.symbol}</b> <span className={'cc-'+item.decision}>{item.decision}</span> · {item.score ?? '—'} / 100 · {item.stage} · {item.reason} {item.pnl!=null&&money(item.pnl)}</summary>
  <small>{item.stock_id} · Session {item.session_id} · Journey {item.journey_id}</small>
  {item.entry!=null&&<p>Entry {money(item.entry)} · Exit {money(item.exit)} · Orders {item.order_ids.join(', ')}</p>}
  {item.events.map(({at,stage,reason,decision,...data}:Row,i:number)=><div className="cc-event" key={i}>
    <small>{new Date(at).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</small>
    <p><b>{stage}</b> · {decision} {reason}</p>
    {Object.values(data).some(v=>v!=null)&&<details><summary>Evidence</summary>
     <pre>{JSON.stringify(data,(_,v)=>v===null?undefined:v,2)}</pre></details>}
  </div>)}
 </details>
}

export function Journeys({session='',initial=''}:{session?:string,initial?:string}){
 const [term,search]=useState(initial)
 const [decision,filter]=useState('')
 const [offset,page]=useState(0)
 const query=new URLSearchParams({search:term,session,decision,offset:String(offset)})
 const {data,error}=useManual({queryKey:['journeys',query.toString()],queryFn:()=>api('journeys?'+query)})
 return <section className="cc-history">
  <div className="controls"><b>Stock journeys</b>
   <input aria-label="Search journeys" maxLength={96} placeholder="Symbol, ID or reason" value={term} onChange={e=>{search(e.target.value);page(0)}}/>
   <select aria-label="Journey decision" value={decision} onChange={e=>{filter(e.target.value);page(0)}}>
    <option value="">All decisions</option><option>BUY</option><option>SELL</option><option>WAIT</option><option>BLOCK</option>
   </select><small>{data?.total ?? '—'} opportunities</small>
  </div>
  {error?.message}
  {data?.rows?.map((r:Row)=><Timeline item={r} key={r.journey_id}/>)}
  {data?.total===0&&<p>No matching opportunities yet.</p>}
  {!!(offset||data?.total>30)&&<div className="controls">
   <button disabled={!offset} onClick={()=>page(offset-30)}>Previous</button>{1+offset/30}
   <button disabled={offset+30>=data?.total} onClick={()=>page(offset+30)}>Next</button>
  </div>}
 </section>
}

export function Orders({state}:{state?:Row}){
 const [focus,set]=useState('')
 if(!state)return null
 return <section><b>Command orders · {state.config.mode}</b>
 {state.orders.length===0&&<p>No orders in this session.</p>}
 {state.orders.map((r:Row)=><div className="cc-ticket" key={r.id}>
  <button onClick={()=>set(focus===r.journey_id?'':r.journey_id)}>{r.symbol} · {r.side} {r.quantity}</button>
  {r.status} · {money(r.fill ?? r.limit)} <small>{r.broker_id||r.id}</small>
 </div>)}
 {focus&&<Journeys key={focus} initial={focus}/>}
 </section>
}
