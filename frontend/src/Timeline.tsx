import {useManual} from './hooks/useManual'
import {useContext,useState} from 'react'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {Stock} from './Stock'
import {api,type Row} from './services/api'

export function Journey({symbol,trace}:{symbol?:string,trace?:string}){
 const ctx=useContext(Stock)
 if(!ctx||!symbol)return null
 return <button className="journeyLink" onClick={()=>ctx.open('/journey',{symbol,trace,scan:undefined,source:symbol===ctx.stock.symbol?ctx.stock.source:'Dhan'})}>View Journey</button>
}
export function useEvents(symbol='',trace='',offset=0,date="",inbox=false){
 const query=new URLSearchParams({offset:String(offset)})
 if(date)query.set('day',date)
 if(inbox)query.set('inbox','true')
 if(symbol)query.set('symbol',symbol)
 if(trace)query.set('trace',trace)
 return useManual({queryKey:['timeline',symbol,trace,offset,date,inbox],queryFn:()=>api('timeline?'+query),retry:false})
}
export function Inbox(){
 const {open}=useContext(Stock)!
 const [visible,show]=useState(false)
 const {data,error}=useEvents('','',0,'',true)
 const client=useQueryClient()
 const save=useMutation({mutationFn:(body:Row)=>api('receipt',body),onSuccess:()=>client.invalidateQueries({queryKey:['timeline']})})
 const read:string[]=data?.read||[]
 const rows:Row[]=(data?.rows||[]).filter((e:Row)=>e.action!=='NO_TRADE'&&e.channel!=='market')
 return <div className="inbox"><button aria-label="Notifications" aria-expanded={visible} onClick={()=>show(!visible)}><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="inline"><path d="M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3zM10 21h4"/></svg> {rows.filter(e=>!read.includes(e.id)).length}</button>
 {visible&&<section><div className="controls"><b>Recent notifications</b><button onClick={()=>show(false)}>Close</button></div>
 {save.error?.message||error?.message||(!rows.length&&'No notifications yet')}
 {rows.map(e=><div key={e.id} className="alertRow"><button onClick={()=>{
   show(false)
   open(e.status==='WAITING FOR APPROVAL'?(e.action.startsWith('Purchase')?'/automation':'/approvals'):e.symbol?'/journey':'/timeline',
     {symbol:e.symbol||'DEMO',trace:e.correlation_id,scan:e.scan_id,source:'Dhan'})
   if(!read.includes(e.id))save.mutate({id:e.id,read:true})
 }}>{e.symbol} · {e.action}</button> <button disabled={save.isPending} onClick={()=>save.mutate({id:e.id,read:!read.includes(e.id)})}>{read.includes(e.id)?'Mark unread':'Mark read'}</button></div>)}</section>}
 </div>
}
const agents:Record<string,string>={M1:'Stock discovery',M2:'Stock analysis',M3:'Strategy evaluation',M4:'Risk checks',M5:'Position monitoring',M6:'Performance'}
export function Timeline({stockOnly=false,filter=''}:{stockOnly?:boolean,filter?:string}){
 const {stock}=useContext(Stock)!
 const [trace,set]=useState(stockOnly?stock.trace||stock.scan||stock.journey||'':'')
 const [date,day]=useState('')
 const [offset,page]=useState(0)
 const symbol=stockOnly?stock.symbol:''
 const all=useEvents(symbol,"",0,date)
 const query=useEvents(symbol,trace,offset,date)
 const rows:Row[]=(query.data?.rows||[]).filter((e:Row)=>(!date||e.at.startsWith(date))&&
   (!filter|| (filter==='errors'?['REJECTED','FAILED'].includes(e.status):filter===e.module)))
 const keys=[...new Set<string>([trace,...(all.data?.rows||[]).map((e:Row)=>e.correlation_id)].filter(Boolean))]
 return <>
 <div className="controls"><select aria-label="Journey" value={trace} onChange={e=>{set(e.target.value);page(0)}}>
 <option value="">All recorded journeys</option>{keys.map(id=><option key={id} value={id}>{id}</option>)}</select>
 <input aria-label="Date in IST" type="date" value={date} onChange={e=>{day(e.target.value);page(0)}}/> IST · newest first
 <button disabled={!offset} onClick={()=>page(offset-150)}>Newer</button><button disabled={!query.data?.more} onClick={()=>page(offset+150)}>Older</button></div>
 {query.isLoading?'Loading history…':query.error?.message||(!rows.length&&<section>No recorded events for this selection. External purchases may predate tracking. Choose another journey or date.</section>)}
 <div className="timeline">{rows.map(e=><article key={e.id}>
 <div className="controls"><strong>{e.module} · {e.agent||agents[e.module]||e.channel}</strong>{e.at.replace('T',' ').slice(0,19)} · {e.status} {e.ms!=null&&e.ms+' ms'}
 {!stockOnly&&<Journey symbol={e.symbol} trace={e.correlation_id}/>}</div>
 <b>{e.symbol} · {e.action}</b> {e.pnl!=null&&' · Net ₹'+e.pnl}
 <p>{e.reason||e.output?.latest?.reason||e.recommendation||e.error}</p>
 {e.output?.report&&<p className="whitespace-pre-wrap">{e.output.report}</p>}
 <details><summary>Evidence and recorded data</summary><pre>{JSON.stringify(e,null,2)}</pre></details>
 </article>)}</div></>
}