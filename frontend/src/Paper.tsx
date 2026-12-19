import { useAudit } from './hooks/useAudit'
import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, type Row } from './services/api'
import { Table, Metrics, money } from './components'

function usePaper(wallet: string) {
    const client = useQueryClient()
    return useMutation({
        mutationFn: (body: Row) => api('paper', { wallet, key: crypto.randomUUID(), ...body }),
        onSuccess: () => client.invalidateQueries({ queryKey: ['desk'] })
    })
}
export function Summary({ s }: { s: Row }) {
    return <><h3>{s.symbol === 'DEMO' ? 'Synthetic replay' : 'NSE paper'} · {s.symbol} · {s.mode}</h3>
        <Metrics values={{ 'Paper equity': money(+s.cash + Number(s.unrealized || 0)), 'Session realised': money(s.daily), 'Open P&L': money(s.unrealized) }} /></>
}
export function Paper({ wallets, activity = false }: { wallets: Row, activity?: boolean }) {
    const [wallet, select] = useState('DEMO')
    const s = wallets[wallet]
    return <>
        <div className="controls"><select value={wallet} onChange={e => select(e.target.value)}>
            <option value="DEMO">DEMO · synthetic replay</option><option value="NSE">NSE · Dhan candles, simulated fills</option></select>
            EMA 9/21 · 5 min · ₹0.05 paper tick · estimated charges on long exits</div>
        <Summary s={s} />
        {activity ? <History key={wallet} s={s} /> : <Controls key={wallet} wallet={wallet} s={s} />}
    </>
}
function Controls({ wallet, s }: { wallet: string, s: Row }) {
    const { mutate, data, error, isPending } = usePaper(wallet)
    const [quantity, setQty] = useState(1)
    const [distance, setDistance] = useState(1)
    return <>
        <section>
            {wallet === 'NSE' ? <form className="controls" onSubmit={e => { e.preventDefault(); mutate({ action: 'select', symbol: new FormData(e.currentTarget).get('symbol') }) }}>
                <input name="symbol" defaultValue={s.symbol} required /><button>Set NSE symbol</button></form> :
                <p>January 2026 synthetic replay · one candle every 3 seconds while running or managing a position.</p>}
            <div className="controls">{['Running', 'Paused', 'Stopped', 'Emergency'].map((action, i) =>
                <button key={action} disabled={isPending} onClick={() => mutate({ action })}>{['Start automation', 'Pause entries', 'Stop automation', 'Emergency stop & exit'][i]}</button>)}</div>
            <p>Stop permits manual orders. Pause blocks all entries. Both keep exit checks active.</p>
            <p>Last processed close {money(s.mark)} · {s.bar || 'No bar yet'} · {s.message}</p>
            {error ? <div className="notice">{error.message}</div> : data && <p role="status">Last command · {data.message}</p>}
            {s.position ? <><Table rows={[s.position]} /><button disabled={isPending} onClick={() => mutate({ action: 'exit' })}>Exit paper position</button></> :
                <><h3>Manual market order · simulated at latest completed close</h3>
                    <div className="controls"><label>Shares <input type="number" min={1} value={quantity} onChange={e => setQty(+e.target.value)} /></label>
                        <label>Stop distance ₹ <input type="number" step=".05" min=".05" value={distance} onChange={e => setDistance(+e.target.value)} /></label>
                        {['BUY', 'SELL'].map(action => <button disabled={isPending} key={action} onClick={() => mutate({ action, quantity, distance })}>{action}</button>)}</div>
                    Estimated value at last mark {money(s.mark ? quantity * s.mark : null)} · risk {money(quantity * distance)} · reward 2×</>}
        </section>
        <section><h3>Paper risk limits</h3>
            <form className="controls" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); mutate({ ...Object.fromEntries(f), trailing: f.has('trailing'), action: 'settings' }) }}>
                {Object.entries({ allocation: 'Allocation ₹', loss: 'Risk per trade ₹', dailyLimit: 'Daily loss ₹', limit: 'Trades per day' }).map(([key, title]) =>
                    <label key={key}>{title} <input className="w-28" name={key} defaultValue={s[key]} type="number" min="1" required /></label>)}
                <label><input type="checkbox" name="trailing" defaultChecked={s.trailing} /> Trail stop on close</label><button disabled={isPending}>Save limits</button></form>
        </section>
        <Table rows={s.events.slice(0, 6)} />
    </>
}
function History({ s }: { s: Row }) {
    const audit = useAudit()
    const [filter, set] = useState('')
    const [trace, inspect] = useState('')
    const rows: Row[] = s.events.filter((r: Row) => (!trace || r.trace === trace) && JSON.stringify(r).toLowerCase().includes(filter.toLowerCase()))
    return <>
        <Metrics values={{ 'Realised P&L': money(s.stats.pnl), 'Win rate': s.stats.winRate ?? '—', 'Maximum drawdown': money(s.stats.drawdown) }} />
        <Table rows={s.stats.strategies} />
        <h3>Recent events · last 200</h3>
        <div className="controls"><input placeholder="Module, date, action…" value={filter} onChange={e => set(e.target.value)} />
            <select value={trace} onChange={e => inspect(e.target.value)}><option value="">All traces</option>
                {[...new Set<string>(s.events.map((r: Row) => r.trace))].map(id => <option key={id}>{id}</option>)}</select></div>
        <Table rows={rows} />
        <h3>API calls · latest 100</h3>
        <Table rows={audit.data?.rows.filter((r: Row) => JSON.stringify(r).toLowerCase().includes(filter.toLowerCase()))} />
    </>
}
