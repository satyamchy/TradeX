import {useManual} from './hooks/useManual'
import { useControls } from './controls'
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
function Summary({ s }: { s: Row }) {
    return <><h3>{s.symbol === 'DEMO' ? 'Synthetic replay' : 'NSE paper'} · {s.symbol} · {s.mode}</h3>
        <Metrics values={{ 'Paper equity': money(+s.cash + Number(s.unrealized || 0)), 'Session realised': money(s.daily), 'Open P&L': money(s.unrealized) }} /></>
}
export function Paper({ wallets, activity = false,symbol="DEMO",tab="/trading",journey }: { wallets: Row, activity?: boolean,symbol?:string,tab?:string,journey?:string }) {
    const [wallet, select] = useState(symbol==='DEMO'?'DEMO':'NSE')
    const s = wallets[wallet]
    return <>
        <div className="controls"><select value={wallet} onChange={e => select(e.target.value)}>
            <option value="DEMO">DEMO · synthetic replay</option><option value="NSE">NSE · Dhan candles, simulated fills</option></select>
            {s.strategy||'EMA'} · 5 min · ₹0.05 paper tick · estimated charges on long exits</div>
        <Summary s={s} />
        {activity ? <History key={wallet} s={s} /> : <Controls journey={symbol===s.symbol?journey:undefined} tab={tab} symbol={symbol} key={wallet} wallet={wallet} s={s} />}
    </>
}
function Controls({ wallet, s, symbol,tab,journey }: { journey?:string,tab:string,wallet: string, s: Row, symbol:string }) {
    const { trading, canBuy, canSell } = useControls()
    const { mutate, data, error, isPending } = usePaper(wallet)
    const [policy,setPolicy]=useState<{strategy:string,requireApproval:boolean}|null>(null)
    const saved={strategy:s.strategy||'EMA',requireApproval:s.requireApproval!==false}
    const current=policy||saved
    const unsaved=current.strategy!==saved.strategy||current.requireApproval!==saved.requireApproval
    const [draft,review]=useState<Row|null>(null)
    const rules=useManual({queryKey:['rules'],queryFn:()=>api('strategies'),enabled:tab==='/automation'})
    const mismatch=wallet==='NSE'&&symbol!=='DEMO'&&s.symbol!==symbol
    const [quantity, setQty] = useState(1)
    const [distance, setDistance] = useState(1)
    return <>
        <section>
            {wallet === 'NSE' ? <form className="controls" onSubmit={e => { e.preventDefault(); mutate({ action: 'select', symbol: new FormData(e.currentTarget).get('symbol') }) }}>
                <input name="symbol" defaultValue={symbol==='DEMO'?s.symbol:symbol} required /><button>Set NSE symbol</button></form> :
                <p>January 2026 synthetic replay · advance an active wallet with Run paper monitoring.</p>}
            {mismatch&&<div className="notice">Wallet still set to {s.symbol}. Set {symbol} explicitly before trading.</div>}
            {tab==='/automation'&&<form className="controls" onSubmit={e=>{
              e.preventDefault()
              mutate({action:'policy',...current,expectedSymbol:s.symbol})
            }}>
              <select name="strategy" aria-label="Automation strategy" disabled={s.mode==="Running"||!!s.position||isPending} value={current.strategy} onChange={e=>setPolicy({...current,strategy:e.target.value})}>{Object.keys(rules.data||{[s.strategy||'EMA']:''}).map(name=><option key={name}>{name}</option>)}</select>
              <label><input type="checkbox" title="When unchecked, eligible signals can fill without confirmation." name="approval" disabled={s.mode==="Running"||!!s.position||isPending} checked={current.requireApproval} onChange={e=>setPolicy({...current,requireApproval:e.target.checked})}/> Require approval before each entry</label>
              <button disabled={!unsaved||isPending||s.mode==='Running'||!!s.position}>Save automation policy</button>
            </form>}
            {unsaved&&<div className="notice">Save the new policy before starting. {current.requireApproval?'Each entry waits for confirmation.':'Eligible signals will fill automatically in this paper wallet.'} <button onClick={()=>setPolicy(null)}>Discard changes</button></div>}
            {tab==='/automation'&&<p>Maximum allocation {money(s.allocation)} · risk per entry {money(s.loss)} · daily loss limit {money(s.dailyLimit)} · {s.count||0} of {s.limit} entries used. The smaller of cash, allocation and risk determines quantity.</p>}
            {s.pendingEntry&&<div className="notice">{s.pendingEntry.side} {s.pendingEntry.quantity} × {s.symbol} at {money(s.pendingEntry.price)} · stop {money(s.pendingEntry.stop)} · target {money(s.pendingEntry.target)}
              <button disabled={isPending||!(s.pendingEntry.side==='BUY'?canBuy:canSell)} onClick={()=>mutate({action:'approve_entry',approval:s.pendingEntry.id})}>Approve entry</button>
              <button disabled={isPending} onClick={()=>mutate({action:'reject_entry',approval:s.pendingEntry.id})}>Reject entry</button></div>}
            <p>Saved policy · {s.requireApproval===false?'Automatic paper fills':'Approval required'} · one open position per wallet</p>
            <div className="controls">{['Running', 'Paused', 'Stopped', 'Emergency'].map((action, i) =>
                <button key={action} disabled={isPending || (action==='Running' && (!trading||mismatch||unsaved||s.mode==='Running'))} onClick={() => mutate({ action,expectedSymbol:s.symbol,journey })}>{[s.mode==='Paused'?'Resume':'Start automation', 'Pause entries', 'Stop automation', 'Emergency stop & exit'][i]}</button>)}</div>
            <p>Stop permits manual orders. Pause blocks all entries. Both keep exit checks active.</p>
            <p>Last processed close {money(s.mark)} · {s.bar || 'No bar yet'} · {s.message}</p>
            {error ? <div className="notice">{error.message}</div> : data && <p role="status">Last command · {data.message}</p>}
            {s.position ? <><Table rows={[{symbol:s.symbol,...s.position}]} /><button disabled={isPending || !(s.position.side==='BUY'?canSell:canBuy)} onClick={() => mutate({ action: 'exit' })}>Exit paper position</button></> :
                tab==='/trading'&&<><h3>Manual market order · simulated at latest completed close</h3>
                    <div className="controls"><label>Shares <input type="number" min={1} value={quantity} onChange={e => {review(null);setQty(+e.target.value)}} /></label>
                        <label>Stop distance ₹ <input type="number" title="Estimated risk equals shares times this distance in rupees." step=".05" min=".05" value={distance} onChange={e => {review(null);setDistance(+e.target.value)}} /></label>
                        {['BUY', 'SELL'].map(action => <button disabled={isPending || mismatch || quantity<1 || !Number.isInteger(quantity) || distance<=0 || !(action==='BUY'?canBuy:canSell)} key={action} onClick={() => review({action,quantity,distance,journey,expectedSymbol:s.symbol,key:crypto.randomUUID()})}>{action==='BUY'?'BUY':'SELL'}</button>)}</div>
                    {draft&&<div className="notice">Review {draft.action==='SELL'?'open short':'open long'} · {wallet} · {draft.expectedSymbol} × {draft.quantity} · risk {money(draft.quantity*draft.distance)} · fills at latest eligible close
                    <button disabled={isPending||draft.expectedSymbol!==s.symbol||!(draft.action==='BUY'?canBuy:canSell)} onClick={()=>{mutate(draft);review(null)}}>Confirm paper order</button>
                    <button onClick={()=>review(null)}>Cancel</button></div>}
                    Estimated value at last mark {money(s.mark ? quantity * s.mark : null)} · risk {money(quantity * distance)} · reward 2×</>}
        </section>
        {tab==='/risk'&&<section><h3>Paper risk limits</h3>
            <form className="controls" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); mutate({ ...Object.fromEntries(f), trailing: f.has('trailing'), action: 'settings' }) }}>
                {Object.entries({ allocation: 'Allocation ₹', loss: 'Risk per trade ₹', dailyLimit: 'Daily loss ₹', limit: 'Trades per day' }).map(([key, title]) =>
                    <label key={key}>{title} <input className="w-28" name={key} defaultValue={s[key]} type="number" min="1" required /></label>)}
                <label>Open positions across wallets <select name="maxPositions" defaultValue={s.maxPositions??2}><option>1</option><option>2</option></select></label>
                <label><input type="checkbox" name="trailing" defaultChecked={s.trailing} /> Trail stop on close</label><button disabled={isPending}>Save limits</button></form>
        </section>}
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
