import { useState } from 'react'
import { Chart } from '../Chart'
import { Table } from '../components'
import { useCandles } from '../hooks/useScanner'
import type { Row } from '../services/api'

const fields: Record<string, string> = {
  rank: '#', symbol: 'Symbol', priority:'Priority', affordability:'Paper funds', score: 'Score', reason: 'Reason', module2: 'Module 2',
  price: 'Close ₹', change: 'Change %', relativeVolume: 'RVOL ×', rsi: 'RSI', vwap: 'VWAP',
  ema9: 'EMA 9', ema21: 'EMA 21', ema50: 'EMA 50', ema200: 'EMA 200', breakout: 'Breakout', sector: 'Sector', company: 'Company',
  provider: 'Source', fetchedAt: 'Last fetched', freshness: 'Freshness', timestamp: 'Bar close · IST'
}
const pageSize = 50
const columnHelp:Record<string,string>={
 rank:'Selected stocks first, then score and symbol.',symbol:'Open the chart and individual checks.',
 score:'Weighted profile fit out of 100.',reason:'Matched strategies or failed conditions.',
 module2:'Status of the local technical report.',price:'Last completed candle close.',
 change:'Change from the previous session close.',relativeVolume:'Session volume divided by average volume at this time.',
 rsi:'Relative strength index from 0 to 100.',vwap:'Volume-weighted average price.',
 breakout:'Close exceeds both prior resistance and the previous session high.',
 sector:'Peer group used for comparison.',company:'Listed company name.',
 freshness:'Whether the latest completed bar is current.',timestamp:'End of the last completed bar in India.'
}
const fmt = (x: unknown) => x == null ? '—' : typeof x === 'number' ? +x.toFixed(2) : typeof x === 'boolean' ? (x ? 'Yes' : 'No') : String(x)
function Detail({ row: r, close }: { row: Row, close: () => void }) {
  const chart = useCandles(r.scanId, r.symbol)
  const [line, set] = useState('fast slow')
  return <section>
    <div className="controls"><h3>{r.symbol} · {r.company} · {r.provider} · {r.freshness}</h3>
      <button className="ml-auto" onClick={close}>Close detail</button></div>
    <details><summary>View Journey</summary><p>{r.journey_id} / Scan {r.scanId}</p>
      <p>{r.discovery?.discovery_methods?.join(' + ')} / {r.reason} / M2 {r.module2}</p>
      <p>{r.discovery?.warnings?.join(' / ')}</p></details>
    {r.news?.map((n:Row)=><p key={n.url}><a href={n.url} target="_blank" rel="noreferrer">{n.title}</a> ({n.publisher}, {n.published}) / {n.exposure}</p>)}
    <p>{r.selected ? 'Selected' : 'Rejected'} · {r.reason}</p>
    {r.price != null && <>
      <select value={line} onChange={e => set(e.target.value)}>
        <option value="fast slow">EMA 9 / 21</option><option value="support resistance">Support / resistance</option>
        <option value="vwap">VWAP</option><option value="upper lower">Bollinger bands</option></select>
      {chart.data?.expired ? "Chart cache expired. Run a new scan for fresh candles." : chart.data ? <Chart bars={chart.data.bars} lines={line.split(' ')} volume /> : chart.error?.message || <button disabled={chart.isFetching} onClick={()=>chart.refetch({cancelRefetch:false})}>Fetch saved chart</button>}
      <p>{r.timestamp} · Volume {fmt(r.volume)} vs {fmt(r.averageVolume)} across {r.comparableDays} comparable sessions. Sector return is an equal-weight peer comparison within this scan.</p>
      <Table rows={[{ support: fmt(r.support), resistance: fmt(r.resistance), niftyPct: fmt(r.nifty), sectorPct: fmt(r.sectorChange), relativePct: fmt(r.relativeStrength), ema50: fmt(r.ema50), ema200: fmt(r.ema200), eps: fmt(r.eps), spreadPct: fmt(r.spreadPct), gapPct: fmt(r.gap), dailySma5: fmt(r.dailySma5), dailySma10: fmt(r.dailySma10), atr: fmt(r.atr), macd: fmt(r.macd) }]} />
      <h3>Points · {r.score} / 100</h3><Table rows={[r.breakdown]} />
      {Object.entries(r.conditions as Record<string, Row>).map(([group, conditions]) =>
        <div className="controls" key={group}><b>{group}</b>{Object.entries(conditions).map(([k, v]) =>
          <span key={k} className={v ? 'gain' : 'loss'}>{v ? '✓' : '×'} {k}</span>)}</div>)}
      {r.analysis && <><h3>Module 2 · {r.analysis.provider} · {r.analysis.direction}</h3>
        {r.analysis.recommendation&&<>
          <p>{r.analysis.analysis_mode} / {r.analysis.recommendation} / {r.analysis.data_freshness}</p>
          <p>{r.analysis.reasoning?.join(' ')}</p>
          {r.analysis.strategy&&<p>{r.analysis.strategy} / Indicative entry {r.analysis.suggested_entry} / Target {r.analysis.target} / Stop {r.analysis.stop_loss}</p>}
          <p>{r.analysis.risks?.join(' / ')}</p>
        </>}
        {Object.values(r.analysis.reports as Record<string, string>).map(text => <p key={text}>{text}</p>)}
        <small>Analysis ID {r.analysis.id}</small></>}
    </>}
  </section>
}

import {Journey} from '../Timeline'
import {OpenStock} from '../Stock'

type Props = { scan: Row, rows: Row[], pending: boolean, send: (symbols: string[]) => void }
export function Results({ scan, rows, pending, send }: Props) {
  const [scope, selectScope] = useState(scan.selected ? 'Selected' : 'All')
  const [term, search] = useState('')
  const [sort, order] = useState({ key: 'rank', dir: 1 })
  const [page, go] = useState(0)
  const [picks, choose] = useState<string[]>([])
  const [symbol, inspect] = useState('')
  const detail = rows.find(r => r.symbol === symbol)
  const filtered = rows.filter(r => (scope === 'All' || (scope === 'Selected' ? r.selected : !r.selected)) &&
    [r.symbol, r.company, r.sector, r.reason].join(' ').toLowerCase().includes(term.toLowerCase()))
  filtered.sort((a, b) => {
    const x = a[sort.key], y = b[sort.key]
    if (x == null || y == null) return Number(x == null) - Number(y == null)
    return sort.dir * (x < y ? -1 : x > y ? 1 : 0)
  })
  const eligible = filtered.filter(r => r.selected && !r.analysis).map(r => r.symbol)
  const selected = picks.filter(s => eligible.includes(s))
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize))
  return <>
    {scan.config?.news&&<details open><summary>News and affected sectors ({scan.newsCount??0} headlines screened)</summary>
      {scan.newsUnavailable&&<p>Some feeds unavailable. Market screening continues.</p>}
      <p>Reported headlines only. Sector matches need exposure checks.</p>
      {rows.filter(r=>r.news?.length).slice(0,10).map(r=><p key={r.symbol}><button onClick={()=>inspect(r.symbol)}>{r.symbol} / {r.sector}</button> {r.news[0].title}</p>)}
    </details>}
    <div className="controls">
      <select value={scope} onChange={e => { selectScope(e.target.value); go(0) }}>{['Selected', 'Rejected', 'All'].map(x => <option key={x}>{x}</option>)}</select>
      <input placeholder="Stock, sector or reason" value={term} onChange={e => { search(e.target.value); go(0) }} />
      <button disabled={!eligible.length} onClick={() => choose(eligible.slice(0, 100))}>Select matches</button>
      <button disabled={!selected.length || pending} onClick={() => send(selected)}>Analyse selected ({selected.length})</button>
      <span>{filtered.length} stocks</span></div>
    <section className="overflow-auto">
      <table><thead><tr><th>Research</th>{Object.entries(fields).map(([k, title]) => <th key={k}>
        <button title={columnHelp[k] ?? "Exponential moving average over "+k.slice(3)+" bars."} onClick={() => { order({ key: k, dir: sort.key === k ? -sort.dir : 1 }); go(0) }}>{title} {sort.key === k ? (sort.dir === 1 ? '↑' : '↓') : ''}</button></th>)}</tr></thead>
        <tbody>{filtered.slice(page * pageSize, (page + 1) * pageSize).map(r => <tr key={r.symbol}>
          <td><Journey symbol={r.symbol} trace={scan.id}/><OpenStock symbol={r.symbol} scan={scan.id} source={r.provider} minutes={r.minutes}/> {r.selected && !r.analysis ? <><input type="checkbox" aria-label={'Select ' + r.symbol} checked={selected.includes(r.symbol)}
            onChange={e => choose(e.target.checked ? [...selected, r.symbol] : selected.filter(s => s !== r.symbol))} />{' '}
            <button disabled={pending} onClick={() => { inspect(r.symbol); send([r.symbol]) }}>Analyse</button></> : r.selected ? 'Analysed' : 'Rejected'}</td>
          {Object.keys(fields).map(k => <td key={k} className={k === 'reason' ? 'reason' : k === 'change' ? (r.change < 0 ? 'loss' : 'gain') : ''}>
            {k === 'symbol' ? <button onClick={() => inspect(r.symbol)}>{r.symbol}</button> : fmt(r[k])}</td>)}</tr>)}</tbody></table>
      {!filtered.length && <p>No rows in this view.</p>}</section>
    <div className="controls"><button disabled={page === 0} onClick={() => go(page - 1)}>Previous</button>
      {page + 1} / {pages}<button disabled={page + 1 >= pages} onClick={() => go(page + 1)}>Next</button>Open a symbol for its chart and screening checks.</div>
    {detail && <Detail row={detail} close={() => inspect('')} />}
  </>
}
