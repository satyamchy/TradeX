import { useAuth, Users, Profile, BrokerSettings, Logout } from '../Auth'
import { Guardian } from '../Guardian'
import Scanner from '../scanner/Scanner'
import { Paper, Summary } from '../Paper'
import { Study } from '../Study'
import { Market } from '../Market'
import { NavLink, Routes, Route, Navigate } from 'react-router-dom'
import { useState } from 'react'
import { useDesk } from '../hooks/useDesk'
import { Table, Metrics, money } from '../components'

const books = ['Orders', 'Positions', 'Holdings', 'Trades']
export default function AppRoutes() {
  const user = useAuth()
  const { data: d, online, isError } = useDesk()
  const [mini, toggle] = useState(false)
  if (!d) return <main>{isError ? 'Backend unavailable · retrying…' : 'Opening workspace…'}</main>
  const a = d.account
  const funds = <><Metrics values={{ 'Available balance': money(a.available), 'Used margin': money(a.used), 'Last sync · IST': a.synced?.slice(11, 19) ?? '—' }} /></>
  const pages: Record<string, React.ReactNode> = {
    Dashboard: <><Summary s={d.wallets.DEMO} /><Summary s={d.wallets.NSE} /><h3>Dhan account · read only</h3>{funds}
      <h3>Broker positions</h3><Table rows={a.Positions} />
      <h3>Latest orders</h3><Table rows={a.Orders?.slice(0, 8)} /></>,
    'Stock Scanner': <Scanner live={d.scanner} />,
    'Market Watch': <Market />,
    'Strategies and Signals': <Study />, Backtesting: <Study test />,
    Trading: <Paper wallets={d.wallets} />, 'Activity and Analytics': <Paper wallets={d.wallets} activity />,
    Funds: funds,
    ...Object.fromEntries(books.map(name => [name, ['Positions', 'Holdings'].includes(name) ? <Guardian book={name} rows={d.guardian || []} account={a} exits={d.guardianExits || []} /> : <Table rows={a[name]} />])),
    Settings: <BrokerSettings />, Profile: <Profile />,
    ...(user.role === 'OWNER' ? { 'User Management': <Users /> } : {})
  }
  const path = (name: string) => name === 'Stock Scanner' ? '/scanner' : name === 'Dashboard' ? '/' : '/' + name.toLowerCase().replaceAll(' ', '-')
  return <div className={mini ? 'shell mini' : 'shell'}>
    <aside><button onClick={() => toggle(!mini)} aria-label="Toggle navigation">☰</button> {!mini && <b>Trade<span>X</span></b>}
      <nav>{Object.keys(pages).map(name => <NavLink key={name} title={name} to={path(name)}>{mini ? name.slice(0, 2) : name}</NavLink>)}</nav><Logout /></aside>
    <div className="min-w-0"><header><strong>PAPER</strong> {user.username} NSE weekday hours · {d.session ? 'Open' : 'Closed'} <span className="ml-auto">{online ? '● Streaming' : 'Reconnecting…'}</span> Dhan · {a.status === 'Connected' ? 'Connected' : 'Offline'}</header>
      <main>{isError && <div className="notice">Connection lost · displayed balances may be stale</div>}{a.status !== 'Connected' && <div className="notice">{a.status}</div>}
        {d.guardian?.filter((r: any) => r.approval).map((r: any) => <div className="notice" key={r.id}><NavLink to={path(r.book)}>{r.symbol} · loss exit pending · review in {r.book} →</NavLink></div>)}
        <Routes>{Object.entries(pages).map(([name, page]) => <Route key={name} path={path(name)} element={<><h1>{name}</h1>{page}</>} />)}<Route path="*" element={<Navigate to="/" replace/>}/></Routes>
      </main></div></div>
}
