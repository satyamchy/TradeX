import {HelpButton,HelpProvider} from '../Help'
import {useAuth,Users,Profile,BrokerSettings,Logout,TradingControls} from '../Auth'
import {Workflow} from '../Workflow'
import {Guardian} from '../Guardian'
import Scanner from '../scanner/Scanner'
import {Paper} from '../Paper'
import {Study} from '../Study'
import {Market} from '../Market'
import {Link,Navigate,useLocation,useNavigate} from 'react-router-dom'
import {useState,useEffect} from 'react'
import {useDesk} from '../hooks/useDesk'
import {Table,Metrics,money} from '../components'
import {Agents,Research,Providers,Outcomes} from '../Agents'
import {Preferences} from '../Preferences'
import {Library,Daily} from '../Strategies'
import {Timeline,Inbox,Journey} from '../Timeline'
import {Home,Stock,Search,Overview,type Instrument} from '../Stock'
import type {Row} from '../services/api'

function BrokerAccess({account}:{account:Row}){
 const books=['Orders','Positions','Holdings','Trades']
 const unavailable=books.filter(key=>!Array.isArray(account[key]))
 return <section aria-label="Dhan permissions">
  <h3>Dhan access</h3>
  {account.synced ? <>
   <p>Verified reads &middot; {['Funds',...books.filter(key=>Array.isArray(account[key]))].join(', ')}</p>
   {!!unavailable.length&&<p role="alert">Unavailable reads &middot; {unavailable.join(', ')}</p>}
  </> : <p>Account reads unverified &middot; {account.status}</p>}
  <p>Market Watch checks quotes and candles separately.</p>
  <p>Token write permission is unverified. TradeX disables broker writes and only simulates orders.</p>
 </section>
}

// Each group maps existing hash routes to the destination tab in its sidebar section.
export default function AppRoutes(){
 const user=useAuth()
 const {data:d,online,isError}=useDesk()
 const [mini,toggle]=useState(false)
 const {pathname,search}=useLocation()
 const navigate=useNavigate()
 const key='tradex.stock.'+user.id
 const params=new URLSearchParams(search||sessionStorage.getItem(key)||'')
 const raw=params.get('symbol')||'DEMO'
 const symbol=/^[A-Z0-9&.-]{1,24}$/.test(raw)?raw:'DEMO'
 const minutes=[1,5,15,30].includes(Number(params.get('minutes')))?Number(params.get('minutes')):5
 const source=symbol==='DEMO'?'Synthetic':params.get('source')==='Yahoo'?'Yahoo':'Dhan'
 const journey=params.get("journey")||undefined
 const stock:Instrument={symbol,minutes,source,journey,rule:params.get('rule')||undefined,scan:params.get('scan')||undefined,trace:params.get('trace')||undefined}
 function url(path:string,patch:Partial<Instrument>={}){
   if(patch.symbol&&patch.symbol!==symbol&&!patch.journey)patch={scan:undefined,journey:undefined,trace:undefined,...patch}
   const next=new URLSearchParams()
   Object.entries({...stock,...patch}).forEach(([k,v])=>{if(v)next.set(k,String(v))})
   return path+'?'+next
 }
 function open(path:string,patch?:Partial<Instrument>){navigate(url(path,patch))}
 useEffect(()=>{
   if(!search)navigate(url(pathname),{replace:true})
   sessionStorage.setItem(key,url('').slice(1))
 },[pathname,search,key])
 if(!d)return <main>{isError?'Backend unavailable · retrying…':'Opening workspace…'}</main>
 const a=d.account
 const approvals=(d.guardian||[]).filter((r:Row)=>r.approval)
 const guardian=(book:string,rows=d.guardian||[])=><Guardian book={book} rows={rows} account={a} exits={d.guardianExits||[]}/>
 const study=(test=false)=><Study source={source} journey={journey} rule={stock.rule} test={test} symbol={symbol} minutes={minutes}/>
 const paper=(activity=false)=><Paper journey={journey} tab={pathname} wallets={d.wallets} activity={activity} symbol={symbol}/>
 const groups:Record<string,Record<string,[string,React.ReactNode]>>={
  Dashboard:{'/':['Overview',<><Home desk={d}/><Workflow page="Dashboard" desk={d}/></>]},
  Discover:{'/market-watch':['Market Watch',<Market/>],'/scanner':['Stock Scanner',<Scanner live={d.scanner}/>],'/schedule':['Saved scans & schedule',<Preferences path="schedule"/>]},
  'Stock Workspace':{'/stock':['Overview & chart',<Overview desk={d}/>],'/daily':['Swing & long term',<Daily/>],'/research':['AI research',<Research/>],'/technical':['Technical',<Overview desk={d} technical/>],'/strategies-and-signals':['Signals',study()],'/backtesting':['Backtest',study(true)],'/journey':['View Journey',<Timeline stockOnly/>],'/history':['Stock history',<Table rows={Object.values<Row>(d.wallets).flatMap(s=>s.events||[]).filter(e=>e.symbol===symbol)}/>]},
  Strategies:{'/strategies':['Strategy library',<Library/>],'/compare':['Compare & select',<Library compare/>]},
  Trading:{'/trading':['Manual',paper()],'/automation':['Automation',paper()],'/risk':['Risk limits',paper()]},
  Portfolio:{'/positions':['Positions',guardian('Positions')],'/holdings':['Holdings',guardian('Holdings')],'/approvals':['Exit approvals',approvals.length?['Positions','Holdings'].map(book=><div key={book}>{guardian(book,approvals)}</div>):<section>No pending exits</section>]},
  'Orders & Funds':{'/orders':['Orders',<Table rows={a.Orders}/>],'/trades':['Trades',<Table rows={a.Trades}/>],'/funds':['Funds',<Metrics values={{'Available balance':money(a.available),'Used margin':money(a.used),'Last sync · IST':a.synced?.slice(11,19)??'—'}}/>],'/broker-sync':['Broker sync',<section>Dhan · read only · {a.status} · {a.synced||'No sync yet'} <Link to={url('/settings')}>Connection settings</Link> <BrokerAccess account={a}/></section>]},
  Activity:{'/timeline':['Timeline',<Timeline/>],'/agents':['Agents',<Agents desk={d}/>],'/outcomes':['Outcomes',<Outcomes/>],'/review':['AI feedback',<Research kind="review"/>],'/decisions':['Decisions',<Timeline filter="M3"/>],'/errors':['Errors',<Timeline filter="errors"/>],'/activity-and-analytics':['Performance & API calls',paper(true)]},
  Settings:{'/profile':['Profile',<Profile/>],'/controls':['Controls',<TradingControls/>],'/settings':['Dhan connection',<><BrokerSettings/><BrokerAccess account={a}/></>],'/providers':['AI providers',<Providers/>],'/notifications':['Notifications',<Preferences path="notifications"/>]}
 }
 if(user.role==='OWNER')groups.Settings['/user-management']=['User Management',<Users/>]
 const active=Object.keys(groups).find(g=>Object.hasOwn(groups[g],pathname))
 if(!active)return <Navigate to={url('/')} replace/>
 const tabs=groups[active]
 const disabled=Object.entries(user.controls??{}).filter(([,v])=>!v).map(([k])=>k.replace('_',' '))
 return <HelpProvider current={pathname} groups={groups}><Stock.Provider value={{stock,open}}><div className={mini?'shell mini':'shell'}>
 <aside><button onClick={()=>toggle(!mini)} aria-label="Toggle navigation">☰</button> {!mini&&<b>Trade<span>X</span></b>}
 <nav>{Object.entries(groups).map(([group,items],i)=><Link className={group===active?'active':''} key={group} title={group} aria-label={group} to={url(Object.keys(items)[0])}>{mini?['DB','DI','SW','ST','TR','PF','OF','AC','SE'][i]:group}</Link>)}<HelpButton nav mini={mini}/></nav><Logout/></aside>
 <div className="min-w-0"><header><strong title="Dhan is read-only. All orders here are simulated.">PAPER</strong><Search/><Inbox/><Link to={url('/stock')}>{symbol} ↗</Link>
 <span className="ml-auto">{online?'● Streaming':'Reconnecting…'}</span>NSE · {d.session?'Open':'Closed'} · Dhan {a.status}
 <Link to={url('/profile')}>{user.username}</Link></header>
 <main key={url(pathname)}><h1>{active}<HelpButton label={tabs[pathname][0]}/></h1>
 {Object.keys(tabs).length>1&&<div className="subpages">{Object.entries(tabs).map(([path,[name]])=><Link key={path} className={pathname===path?'active':''} to={url(path)}>{name}</Link>)}</div>}
 {isError&&<div className="notice">Connection lost · balances may be stale</div>}
 {!user.controls&&<div role="alert" className="notice">Controls unavailable. Check that /api/v1/auth/me returns all four controls from the current TradeX backend. New entries and analysis are disabled here. Existing automation may still run.</div>}
 {user.controls&&(!user.controls.trading||!user.controls.selling||!user.controls.buying)&&active!=="Settings"&&<p className="loss">Blocked trade directions also block matching protective and emergency paper exits.</p>}
 {disabled.length>0&&<div className="notice">Disabled in <Link to={url('/controls')}>Profile controls</Link> · {disabled.join(', ')}. Side restrictions also apply to exits.</div>}
 {Object.entries<Row>(d.wallets).map(([name,s])=>s.pendingEntry&&<div className="notice" key={name}><Link to={url('/automation',{symbol:s.symbol,trace:s.pendingEntry.trace})}>{name} · {s.symbol} entry approval required →</Link></div>)}
 {approvals.map((r:Row)=><div className="notice" key={r.id}><Link to={url('/approvals',{symbol:r.symbol,trace:r.id})}>{r.symbol} · review loss exit →</Link></div>)}
 {['Stock Workspace','Strategies','Trading'].includes(active)&&<section className="controls stockContext"><strong>{symbol}</strong>{symbol==='DEMO'?'Replay · Synthetic':<>NSE <select title="Yahoo is research only. NSE paper fills use Dhan." aria-label="Data source" value={source} onChange={e=>open(pathname,{source:e.target.value,minutes:[5,15].includes(minutes)?minutes:5})}><option>Dhan</option><option>Yahoo</option></select></>}
 <select title="Minutes per chart candle. Automation uses five-minute bars." aria-label="Timeframe" value={minutes} onChange={e=>open(pathname,{minutes:+e.target.value})}>{(source==="Yahoo"?[5,15]:[1,5,15,30]).map(m=><option key={m} value={m}>{m} min</option>)}</select>
 <div className="controls stockSteps"><Journey symbol={symbol} trace={stock.trace||stock.scan||journey}/><Link to={url('/scanner')}>Discover</Link> → <Link to={url('/stock')}>Research</Link> → <Link to={url('/trading')}>Trade</Link> → <Link to={url('/positions')}>Monitor</Link></div></section>}
 {tabs[pathname][1]}</main></div></div></Stock.Provider></HelpProvider>
}