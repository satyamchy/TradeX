import {useManual} from './hooks/useManual'
import {useQueryClient,useMutation} from '@tanstack/react-query'
import {api} from './services/api'
import { useState } from 'react'
import { useAuth } from './Auth'
import { Chart } from './Chart'
import { useMarket, useWatch } from './hooks/useMarket'
import { Table } from './components'

import {OpenStock} from './Stock'

export function Market() {
  const watchKey = `tradex.watch.${useAuth().id}`
  const client=useQueryClient()
  const list=useManual({queryKey:[watchKey],queryFn:()=>api('watchlist')})
  const save=useMutation({mutationFn:(symbols:string[])=>api('watchlist',{symbols}),onSuccess:result=>client.setQueryData([watchKey],result)})
  const watch:string[]=list.data?.symbols??JSON.parse(localStorage[watchKey] || '["RELIANCE","TCS"]')
  const [symbol, choose] = useState(watch[0] || 'DEMO')
  const [minutes, change] = useState(5)
  const [overlay, show] = useState('fast slow')
  const [source, setSource] = useState("AUTO")
  const [exchange, setExchange] = useState("NSE")
  const { quotes, signals } = useWatch(watch, source)
  const chart = useMarket({ symbol, minutes, source, exchange })
  const {data,error} = chart
  function update(list: string[], next: string) {
    save.mutate(list,{onSuccess:()=>{localStorage[watchKey]=JSON.stringify(list);choose(next)}})
  }
  return <>
    <p>Dhan account reads and missing books are listed under Orders &amp; Funds, Broker sync. Token write access is unverified. Broker orders are disabled.</p>
    {(save.error||list.error)&&<p role="alert">{save.error?.message||list.error?.message}</p>}
    <form className="controls" onSubmit={e => {
      e.preventDefault()
      const input = e.currentTarget.elements.namedItem('ticker') as HTMLInputElement
      const name = input.value.toUpperCase()
      update([...new Set([...watch, name])], name); input.value = ''
    }}>
      <input name="ticker" placeholder="NSE symbol" pattern="[A-Za-z0-9&.\-]{1,24}" required /><button disabled={!list.data||save.isPending||watch.length >= 12}>Add to watchlist</button>
      <select value={symbol} onChange={e => choose(e.target.value)}>{[...new Set([...watch,symbol, 'DEMO'])].map(s => <option key={s}>{s}</option>)}</select>
      {watch.includes(symbol) && <button type="button" disabled={!list.data||save.isPending} onClick={() => { const list = watch.filter(s => s !== symbol); update(list, list[0] || 'DEMO') }}>Remove</button>}
      <select value={minutes} onChange={e => change(+e.target.value)}>{[1, 5, 15, 25, 30, 60, 1440].map(m => <option value={m} key={m}>{m===1440?"Daily":m+" min"}</option>)}</select>
      <select aria-label="Candle exchange" value={exchange} onChange={e=>setExchange(e.target.value)}><option>NSE</option><option>BSE</option></select>
      <select aria-label="Data source" value={source} onChange={e=>setSource(e.target.value)}><option>AUTO</option><option>DHAN</option><option>YAHOO_FINANCE</option></select>
      <button type="button" disabled={chart.isFetching} onClick={()=>chart.refetch({cancelRefetch:false})}>{data?'Refresh candles':'Fetch candles'}</button>
      {exchange==='NSE'&&<OpenStock symbol={symbol} minutes={minutes} source={source}/>}
      <select value={overlay} onChange={e => show(e.target.value)}><option value="fast slow">EMA 9 / 21</option><option value="vwap">VWAP</option><option value="upper sma lower">Bollinger bands</option></select>
    </form>
    {exchange==="NSE"&&!!watch.length && <>
      <div className="controls"><button disabled={signals.isFetching} onClick={()=>signals.refetch({cancelRefetch:false})}>Run EMA scan</button>5 min · up to 12 symbols</div>
      {(signals.data||signals.error||signals.isFetching) && (signals.error ? signals.error.message : signals.data ? <Table rows={signals.data.rows} /> : 'Scanning…')}
      {source!=="YAHOO_FINANCE"&&watch.some(s => s !== 'DEMO') && <><h3>Dhan quotes · {quotes.data?.fetchedAt||'not fetched'}</h3><button disabled={quotes.isFetching} onClick={()=>quotes.refetch({cancelRefetch:false})}>Refresh quotes</button>{quotes.error ? <p role="alert">{quotes.error.message} <button disabled={quotes.isFetching} onClick={()=>quotes.refetch({cancelRefetch:false})}>Retry quotes</button></p> : quotes.data ? <Table rows={quotes.data.rows} /> : null}</>}
    </>}
    {error ? <div className="notice">{error.message}</div> : !data ? chart.isFetching?'Loading candles…':'Fetch candles to see the chart' : <section><h3>{symbol} · {data.source} · {data.fetchedAt} {data.resampled&&"· Resampled"}</h3>
      <Chart bars={data.bars} lines={overlay.split(' ')} />
      <Table rows={[Object.fromEntries(Object.entries(data.bars.at(-1)).map(([k, v]) => [k, k === 'time' ? new Date(Number(v) * 1000).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : v == null ? '—' : Number(v).toFixed(2)]))]} /></section>}
  </>
}
