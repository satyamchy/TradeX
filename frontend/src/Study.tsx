import {useManual} from './hooks/useManual'
import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { api, type Row } from './services/api'
import { Metrics, Table, money } from './components'
import {Journey} from './Timeline'
import { Equity } from './Equity'

export function Study({ test = false,symbol="DEMO",minutes=5,rule="EMA",source,journey }: { test?: boolean,symbol?:string,minutes?:number,rule?:string,source?:string,journey?:string }) {
    const { data: rules } = useManual({ queryKey: ['rules'], queryFn: () => api('strategies') })
    const settings=useManual({queryKey:['strategy-settings'],queryFn:()=>api('strategy-settings')})
    const [strategy, choose] = useState(rule)
    const { data, error, mutate, isPending, reset } = useMutation({ mutationFn: (q: Row) => api(test ? 'backtest' : 'signals', q) })
    return <>
        <section><h3>{strategy} · v1</h3>
            <p>{rules?.[strategy]}. Buy bullish signals and sell bearish signals. Signals last one bar. Stop at {settings.data?.atr?.[strategy]??1} × ATR. Target at twice the stop distance. Tick assumption ₹0.05.</p>
            {test && <p>One share · next open · stop first on ambiguous bars · closes at the first bar opening from 15:15 IST or the last contiguous close.</p>}
            <form className="controls" onChange={() => reset()} onSubmit={e => {
                e.preventDefault()
                const q: Row = Object.fromEntries(new FormData(e.currentTarget))
                for (const k of ['fast', 'slow', 'minutes']) q[k] = +q[k]
                for (const k of ['start', 'end']) if (!q[k]) delete q[k]
                mutate({...q,journey,source})
            }}>
                <select name="strategy" value={strategy} onChange={e => choose(e.target.value)}>{Object.keys(rules || { EMA: '' }).map(k => <option key={k}>{k}</option>)}</select>
                <label>Symbol <input name="symbol" value={symbol} readOnly required size={12} /></label>
                <label>Minutes <select name="minutes" defaultValue={minutes}>{[1,5,15,25,30,60].map(n => <option key={n}>{n}</option>)}</select></label>
                <span hidden={strategy !== 'EMA'}><label>Fast <input name="fast" type="number" defaultValue={9} min={2} max={50} required /></label>
                    <label>Slow <input name="slow" type="number" defaultValue={21} min={3} max={100} required /></label></span>
                {test && <><label>From <input type="date" name="start" /></label><label>Through <input type="date" name="end" /></label>
                    <label>Capital ₹ <input name="capital" defaultValue="100000" size={9} /></label>
                    <label>Round trip ₹ <input title="Simulated cost in rupees for one completed entry and exit." name="cost" defaultValue="1" size={6} /></label></>}
                <button disabled={isPending}>{isPending ? 'Running…' : test ? 'Run backtest' : 'Evaluate signals'}</button>
            </form>DEMO uses synthetic candles. NSE research uses {source||'Dhan'} history. Up to 90 intraday days. Yahoo availability varies.
        </section>
        {error && <div className="notice">{error.message}</div>}
        {data && <><Journey symbol={symbol} trace={data.correlation_id}/><h3>{data.source} · {data.fetchedAt} · {test ? 'Backtest' : 'Latest evaluation'}</h3>
            {test ? <><Metrics values={{ 'Net P&L': money(data.net), 'Final capital': money(data.capital), 'Trading costs': money(data.costs) }} />
                <h3>{data.wins} wins / {data.trades.length} trades</h3>{data.trades.length > 0 && <Equity trades={data.trades} />}<Table rows={data.trades} /></> : <>
                <Table rows={[data.latest]} /><h3>Historical signals · analysis only</h3><Table rows={data.history} /></>}
        </>}
    </>
}




