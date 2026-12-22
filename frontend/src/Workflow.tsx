import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Row } from './services/api'

const research = [
  ['M1','Select','Scan for momentum and unusual volume. Check the shortlist and data freshness before forwarding candidates.','/scanner','Stock Scanner'],
  ['M2','Analyse','Forward selected stocks from the scanner for a technical report. Market Watch shows quotes and candles for independent review.','/market-watch','Market Watch'],
  ['M3','Decide','Inspect the strategy signal and test it against past bars. Paper automation uses the saved intraday rule independently of scanner reports.','/strategies-and-signals','Strategies and Signals'],
  ['M4','Execute','Check quantity, available cash and risk limits before a simulated entry. No order goes to Dhan.','/trading','Trading'],
  ['M5','Monitor','Track open positions, configure exit rules and review loss approvals with Position Guardian.','/positions','Positions'],
  ['M6','Review','Filter recorded events by module or trace to see decisions, rejections and fills.','/activity-and-analytics','Activity and Analytics']
]
const selling = [
  ['M5','Position','Position Guardian checks available long shares, pending broker sells and the latest mark.','/positions','Positions'],
  ['M5','Trigger','Choose Sell manually or set a target, cutoff or trailing stop. AI suggestions are optional and cannot place orders.','/positions','Positions'],
  ['M5','Validate','Guardian checks quantity and limit price and estimates charges. A net loss requires your approval for those sale terms.','/positions','Positions'],
  ['M5','Paper fill','An eligible limit sale updates simulated quantities and net profit. Broker holdings remain unchanged.','/holdings','Holdings'],
  ['M6','Review','Open the symbol in Recent exit activity for its recorded Guardian history. Paper wallet events also appear in Activity.','/positions','Exit activity']
]
export function Workflow({page,desk}:{page:string,desk:Row}) {
  const [exit,setExit] = useState(['Positions','Holdings'].includes(page))
  const [index,select] = useState(({ 'Stock Scanner':0,'Market Watch':1,'Strategies and Signals':2,Backtesting:2,Trading:3,'Activity and Analytics':5 } as Record<string,number>)[page] ?? 0)
  const steps = exit ? selling : research
  const [code,name,hint,to,label] = steps[index]
  const latest = exit ? desk.guardianExits?.[0] : null
  return <section className="workflow">
    <div className="controls"><b>Process guide</b>
      {['Research & entry','Sell a position'].map((title,i)=>
        <button key={title} aria-pressed={exit===!!i} onClick={()=>{setExit(!!i);select(0)}}>{title}</button>)}
    </div>
    <div className="stages">{steps.map(([module,title,tip],i)=>
      <button key={title} title={tip} aria-pressed={index===i} onClick={()=>select(i)}>
        <small>{module}</small>{title}</button>)}</div>
    <div className="stage-note" aria-live="polite"><b>{code} · {name}</b> {hint} <Link to={to}>{label} →</Link>
      {!exit && index===2 && <Link to="/backtesting">Backtesting →</Link>}
    </div>
    {exit && <p>Latest Guardian event · {latest ? [latest.module,latest.at,latest.symbol,latest.action,latest.status].filter(Boolean).join(' · ') : 'No recorded exits yet'}</p>}
  </section>
}
