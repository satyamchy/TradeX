import {PaperLogs} from '../command/PaperLogs'
import {CommandCenter} from '../command/CommandCenter'
import {Journeys,Orders} from '../command/Journeys'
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
import {api,type Row} from '../services/api'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {refreshView} from '../hooks/useManual'

function BrokerAccess({account}:{account:Row}){
 const books=['Orders','Positions','Holdings','Trades']
 const unavailable=books.filter(key=>!Array.isArray(account[key]))
 return <section aria-label="Dhan permissions">
  <h3>Dhan access</h3>
  {account.tokenStatus&&<div>
    <p>Token · {account.tokenStatus.status} · {account.tokenStatus.web?'Web renewal enabled':'Web renewal off'}</p>
    <p>Expiry · {account.tokenStatus.expires||'Unknown'} · Last renewal · {account.tokenStatus.lastRenewal||'None'}</p>
  </div>}
  {account.synced ? <>
   <p>Verified reads &middot; {['Funds',...books.filter(key=>Array.isArray(account[key]))].join(', ')}</p>
   {!!unavailable.length&&<p role="alert">Unavailable reads &middot; {unavailable.join(', ')}</p>}
  </> : <p>Account reads unverified &middot; {account.status}</p>}
  <p>Market Watch checks quotes and candles separately.</p>
  <p>Token write permission is unverified. Wallet trades are simulated. Live command sessions require explicit authorization and readiness checks.</p>
 </section>
}

// Each group maps existing hash routes to the destination tab in its sidebar section.
export default function AppRoutes(){
 const user=useAuth()
 const desk=useDesk()
 const {data:d,online,isError}=desk
 const client=useQueryClient()
 const refresh=useMutation({mutationFn:async(action:string)=>{
   if(action)await api(action,{})
   await desk.refetch({cancelRefetch:false,throwOnError:true})
   if(!action)await refreshView(client)
 }})
 const [mini,toggle]=useState(false)
 const {pathname,search}=useLocation()
 const navigate=useNavigate()
 const key='tradex.stock.'+user.id
 const params=new URLSearchParams(search||sessionStorage.getItem(key)||'')
 const raw=params.get('symbol')||'DEMO'
 const symbol=/^[A-Z0-9&.-]{1,24}$/.test(raw)?raw:'DEMO'
 const minutes=[1,5,15,25,30,60].includes(Number(params.get('minutes')))?Number(params.get('minutes')):5
 const source=symbol==='DEMO'?'Synthetic':['Yahoo','YAHOO_FINANCE'].includes(params.get('source')||'')?'YAHOO_FINANCE':['Dhan','DHAN'].includes(params.get('source')||'')?'DHAN':'AUTO'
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
 if(!d)return <main>{isError?'Backend unavailable':''}<button onClick={()=>desk.refetch({cancelRefetch:false})}>Fetch workspace</button></main>
 const a=d.account
 const approvals=(d.guardian||[]).filter((r:Row)=>r.approval)
 const guardian=(book:string,rows=d.guardian||[])=><Guardian book={book} rows={rows} account={a} exits={d.guardianExits||[]}/>
 const study=(test=false)=><Study source={source} journey={journey} rule={stock.rule} test={test} symbol={symbol} minutes={minutes}/>
 const paper=(activity=false)=><Paper journey={journey} tab={pathname} wallets={d.wallets} activity={activity} symbol={symbol}/>
 const groups:Record<string,Record<string,[string,React.ReactNode]>>={
  Dashboard:{'/':['Overview',<><CommandCenter state={d.command} account={a}/><Home desk={d}/><Workflow page="Dashboard" desk={d}/></>]},
  Discover:{'/market-watch':['Market Watch',<Market/>],'/scanner':['Stock Scanner',<Scanner live={d.scanner}/>],'/discoveries':['Discovery history',<Journeys/>],'/schedule':['Saved scans & schedule',<Preferences path="schedule"/>]},
  'Stock Workspace':{'/stock':['Overview & chart',<Overview desk={d}/>],'/daily':['Swing & long term',<Daily/>],'/research':['AI research',<Research/>],'/technical':['Technical',<Overview desk={d} technical/>],'/strategies-and-signals':['Signals',study()],'/backtesting':['Backtest',study(true)],'/journey':['View Journey',<Timeline stockOnly/>],'/history':['Stock history',<Table rows={Object.values<Row>(d.wallets).flatMap(s=>s.events||[]).filter(e=>e.symbol===symbol)}/>]},
  Strategies:{'/strategies':['Strategy library',<Library/>],'/compare':['Compare & select',<Library compare/>]},
  Trading:{'/trading':['Manual',paper()],'/command-orders':['Session orders',<Orders state={d.command}/>],'/automation':['Automation',paper()],'/risk':['Risk limits',paper()]},
  Portfolio:{'/positions':['Positions',guardian('Positions')],'/holdings':['Holdings',guardian('Holdings')],'/approvals':['Exit approvals',approvals.length?['Positions','Holdings'].map(book=><div key={book}>{guardian(book,approvals)}</div>):<section>No pending exits</section>]},
  'Orders & Funds':{'/orders':['Orders',<Table rows={a.Orders}/>],'/trades':['Trades',<Table rows={a.Trades}/>],'/funds':['Funds',<Metrics values={{'Available balance':money(a.available),'Used margin':money(a.used),'Last sync · IST':a.synced?.slice(11,19)??'—'}}/>],'/broker-sync':['Broker sync',<section>Dhan · read only · {a.status} · {a.synced||'No sync yet'} <Link to={url('/settings')}>Connection settings</Link> <BrokerAccess account={a}/></section>]},
  Activity:{'/timeline':['Timeline',<Timeline/>],'/paper-logs':['Paper logs',<PaperLogs/>],'/journeys':['Stock journeys',<Journeys/>],'/agents':['Agents',<Agents desk={d}/>],'/outcomes':['Outcomes',<Outcomes/>],'/review':['AI feedback',<Research kind="review"/>],'/decisions':['Decisions',<Timeline filter="M3"/>],'/errors':['Errors',<Timeline filter="errors"/>],'/activity-and-analytics':['Performance & API calls',paper(true)]},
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
 <div className="min-w-0"><header><strong className={d.command?.config.mode==="LIVE"?"loss":""} title="Command Center mode. Wallet trades remain simulated.">{d.command?.config.mode||"PAPER"}</strong><Search/><Inbox/><Link to={url('/stock')}>{symbol} ↗</Link>
 <span className="ml-auto"><button onClick={online||desk.connecting?desk.stop:desk.start}>{online||desk.connecting?'Stop stream':'Stream workspace'}</button></span>NSE · {d.session?'Open':'Closed'} · Dhan {a.status}
 <Link to={url('/profile')}>{user.username}</Link></header>
 <main key={url(pathname)}><h1>{active}<HelpButton label={tabs[pathname][0]}/></h1>
 {Object.keys(tabs).length>1&&<div className="subpages">{Object.entries(tabs).map(([path,[name]])=><Link key={path} className={pathname===path?'active':''} to={url(path)}>{name}</Link>)}</div>}
 <details open={active!=='Dashboard'}><summary>Manual refresh tools</summary>
 <div className="controls manualRefresh">
 <button disabled={refresh.isPending} onClick={()=>refresh.mutate('')}>Refresh view</button>
 <button disabled={refresh.isPending} onClick={()=>refresh.mutate('broker/refresh')}>Refresh Dhan books</button>
 {['Trading','Portfolio'].includes(active)&&<button disabled={refresh.isPending} onClick={()=>refresh.mutate('monitor/refresh')}>Run paper monitoring</button>}
 <small>Manual refresh · Dhan {a.stale?'stale · ':''}{a.synced||'not fetched'} · {online?'Workspace stream on':'Stream off'}</small>
 </div>
 </details>
 {refresh.error&&<p role="alert">{refresh.error.message}</p>}
 {a.tokenStatus?.error&&<div role="alert" className="notice">{a.tokenStatus.error} <Link to={url('/settings')}>Dhan settings</Link></div>}
 {isError&&<div className="notice">Connection lost · balances may be stale</div>}
 {!user.controls&&<div role="alert" className="notice">Controls unavailable. Check that /api/v1/auth/me returns all four controls from the current TradeX backend. New entries and analysis are disabled here. Existing automation may still run.</div>}
 {user.controls&&(!user.controls.trading||!user.controls.selling||!user.controls.buying)&&active!=="Settings"&&<p className="loss">Blocked trade directions also block matching protective and emergency paper exits.</p>}
 {disabled.length>0&&<div className="notice">Disabled in <Link to={url('/controls')}>Profile controls</Link> · {disabled.join(', ')}. Side restrictions also apply to exits.</div>}
 {Object.entries<Row>(d.wallets).map(([name,s])=>s.pendingEntry&&<div className="notice" key={name}><Link to={url('/automation',{symbol:s.symbol,trace:s.pendingEntry.trace})}>{name} · {s.symbol} entry approval required →</Link></div>)}
 {approvals.map((r:Row)=><div className="notice" key={r.id}><Link to={url('/approvals',{symbol:r.symbol,trace:r.id})}>{r.symbol} · review loss exit →</Link></div>)}
 {['Stock Workspace','Strategies','Trading'].includes(active)&&<section className="controls stockContext"><strong>{symbol}</strong>{symbol==='DEMO'?'Replay · Synthetic':<>NSE <select title="Yahoo is research only. NSE paper fills use Dhan." aria-label="Data source" value={source} onChange={e=>open(pathname,{source:e.target.value})}><option>AUTO</option><option>DHAN</option><option>YAHOO_FINANCE</option></select></>}
 <select title="Minutes per chart candle. Automation uses five-minute bars." aria-label="Timeframe" value={minutes} onChange={e=>open(pathname,{minutes:+e.target.value})}>{[1,5,15,25,30,60].map(m=><option key={m} value={m}>{m} min</option>)}</select>
 <div className="controls stockSteps"><Journey symbol={symbol} trace={stock.trace||stock.scan||journey}/><Link to={url('/scanner')}>Discover</Link> → <Link to={url('/stock')}>Research</Link> → <Link to={url('/trading')}>Trade</Link> → <Link to={url('/positions')}>Monitor</Link></div></section>}
 {tabs[pathname][1]}</main></div></div></Stock.Provider></HelpProvider>
}
