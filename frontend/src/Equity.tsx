import {useEffect,useRef} from 'react'
import {createChart,LineSeries,ColorType,type UTCTimestamp} from 'lightweight-charts'
import type {Row} from './services/api'
export function Equity({trades}:{trades:Row[]}){
 const node=useRef<HTMLDivElement>(null)
 useEffect(()=>{
  const chart=createChart(node.current!,{autoSize:true,layout:{background:{type:ColorType.Solid,color:'#111b29'},textColor:'#abbacf'},timeScale:{timeVisible:true}})
  chart.addSeries(LineSeries,{color:'#59dbb7'}).setData(trades.map(t=>({time:(t.time+19800) as UTCTimestamp,value:Number(t.equity)})))
  chart.timeScale().fitContent()
  return ()=>chart.remove()
 },[trades])
 return <section>Equity after trades · IST<div ref={node} style={{height:240}}/><a href="https://www.tradingview.com/">TradingView</a></section>
}
