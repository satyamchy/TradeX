import type {Row} from './services/api'
import {Journey} from './Timeline'
export const money=(x:unknown)=>x==null?'—':Number(x).toLocaleString('en-IN',{style:'currency',currency:'INR'})
export function Metrics({values}:{values:Row}){
 return <div className="grid gap-3 sm:grid-cols-3">{Object.entries(values).map(([k,v])=><section key={k}>{k}<h2>{v}</h2></section>)}</div>
}
export function Table({rows}:{rows?:Row[]}){
 if(!rows?.length)return <section>{rows?'No records yet':'Data unavailable'}</section>
 const scoped=rows.some(r=>r.symbol||r.tradingSymbol)
 const keys=[...new Set(rows.flatMap(r=>Object.keys(r)))]
 return <section className="overflow-auto max-h-96"><table><thead><tr>{scoped&&<th>Lifecycle</th>}{keys.map(k=><th key={k}>{k.replace(/[A-Z]/g,' $&')}</th>)}</tr></thead>
 <tbody>{rows.map((r,i)=><tr key={i}>{scoped&&<td><Journey symbol={r.symbol||r.tradingSymbol} trace={r.trace||r.correlation_id}/></td>}{keys.map(k=><td key={k} className={/profit|pnl/i.test(k)?r[k]<0?'loss':'gain':''}>{r[k]==null?'—':typeof r[k]==='object'?JSON.stringify(r[k]):String(r[k])}</td>)}</tr>)}</tbody></table></section>
}

