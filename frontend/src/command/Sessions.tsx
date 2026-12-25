import {useManual} from '../hooks/useManual'
import {useState} from 'react'
import {api,type Row} from '../services/api'
import {money} from '../components'
import {Journeys} from './Journeys'
import {Curve} from './Setup'

export function Sessions(){
 const [offset,page]=useState(0)
 const {data,error}=useManual({queryKey:['sessions',offset],queryFn:()=>api('command/sessions?offset='+offset)})
 return <section>
  <h3>Session evaluation</h3>
  {error?.message}
  {data?.rows?.length===0&&'Start a paper session to compare performance here.'}
  {data?.rows?.map((session:Row)=><Report session={session} key={session.id}/>)}
  {(!!offset||data?.more)&&<div className="controls">
    <button disabled={!offset} onClick={()=>page(offset-20)}>Previous</button>
    <button disabled={!data?.more} onClick={()=>page(offset+20)}>Next</button>
  </div>}
 </section>
}

function Report({session:s}:{session:Row}){
 const [open,toggle]=useState(false)
 const result=s.evaluation.strategies[0]
 return <details className="cc-timeline" onToggle={e=>toggle(e.currentTarget.open)}>
  <summary>{new Date(s.created).toLocaleDateString('en-IN')} · {s.config.mode} · {s.config.strategy} · {s.config.watchlist.join(', ')} · {s.stats.closed} closed · {money(s.stats.net)}</summary>
  {open&&<>
   <p>Win rate {s.evaluation.winRate||'—'} · Max closed drawdown {money(s.evaluation.drawdown)} · Expectancy {money(result?.expectancy)} · Profit factor {result?.profitFactor??'—'}</p>
   <Curve rows={s.equity}/>
   <Journeys session={s.id}/>
  </>}
 </details>
}
