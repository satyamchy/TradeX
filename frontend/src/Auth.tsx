import {useManual} from './hooks/useManual'
import { HelpButton, HelpProvider } from './Help'
import { createContext, useContext, useEffect, useState, type ReactNode, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, type Row } from './services/api'
import { useDesk } from './hooks/useDesk'
import { Metrics, money } from './components'
import { DeskControls, unavailableControls, validControls } from './controls'
import AppRoutes from './routes/AppRoutes'
import { Navigate, Route, Routes, useLocation, NavLink } from 'react-router-dom'

const Auth = createContext<Row>({})
export const useAuth = () => useContext(Auth)

function Form({ children, submit, label }: { children: ReactNode, submit: (data:Row)=>Promise<unknown>, label:string }) {
  const [message, set] = useState('')
  const [busy, wait] = useState(false)
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = e.currentTarget
    wait(true)
    try {
      await submit(Object.fromEntries(new FormData(form)))
      if (label !== "Save access") form.reset()
      set('Saved')
    } catch (err) { set((err as Error).message) }
    finally { wait(false) }
  }
  return <form className="auth-form" onSubmit={send}>{children}
    <button disabled={busy}>{busy ? 'Please wait...' : label}</button>
    {message && <small role="status">{message}</small>}
  </form>
}

function field(name:string,label:string,type='text',value='',auto='off') {
  return <label>{label}<input required name={name} type={type} defaultValue={value}
    autoComplete={auto} minLength={auto==='new-password'?12:undefined} /></label>
}

export default function AuthRoot() {
  const [user,set] = useState<Row|null>(null)
  const [resume,resuming]=useState(false)
  const [failure,failed]=useState('')
  const client = useQueryClient()
  useEffect(()=>{
    function clear() { client.clear(); set(null); location.hash='/login' }
    window.addEventListener('signed-out',clear)
    return ()=>window.removeEventListener('signed-out',clear)
  },[client])
  async function openSession(){
    if(resume)return
    resuming(true)
    failed('')
    try {
      const current=await api('auth/me')
      client.clear()
      if(current.role!=='VIEWER'||current.dashboard_id){
        await client.fetchQuery({queryKey:['desk'],queryFn:()=>api('snapshot'),retry:false})
      }
      set(current)
    }catch(e){failed((e as Error).message)}
    finally{resuming(false)}
  }
  if (!user) return <div className="auth-screen"><section>
    <HelpProvider current="/login" groups={{Account:{'/login':['Sign in',null]}}}><h1>Trade<span>X</span><HelpButton label="Sign in"/></h1></HelpProvider><p>Private trading workspace</p>
    <Form label="Sign in" submit={async data=>{
      await api('auth/login',data)
      location.hash='/'
      await openSession()
    }}>{field('login','Username or email','text','','username')}
      {field('password','Password','password','','current-password')}</Form>
    <button disabled={resume} onClick={openSession}>Fetch existing session</button>
    {failure&&<p role="alert">{failure}</p>}
    <small>Access is managed by your workspace owner.</small>
  </section></div>
  const controls = validControls(user.controls) ? user.controls : null
  // Signed-out users see Login. Viewers get the restricted dashboard and profile routes.
  return <Auth.Provider value={{...user,controls,updateControls:(next:Row)=>set(current=>current && {...current,controls:next})}}>
    {user.role==='VIEWER' ? <Viewer/> :
      <DeskControls.Provider value={controls ?? unavailableControls}><AppRoutes/></DeskControls.Provider>}
  </Auth.Provider>
}

export function Logout() {
  return <button onClick={async()=>{await api('auth/logout',{}); location.hash='/login'; location.reload()}}>Sign out</button>
}

export function TradingControls() {
  const {controls,updateControls}=useAuth()
  const [busy,wait]=useState(false)
  const [message,set]=useState('')
  async function toggle(key:string) {
    wait(true)
    try {
      updateControls(await api('auth/controls',{field:key,enabled:!controls[key]}))
      set('Saved')
    } catch (error) { set((error as Error).message) }
    finally { wait(false) }
  }
  if (!controls) return <p>Controls unavailable</p>
  return <section className="preferences">
    <b>Paper trading controls</b>
    <p>Changes save immediately. Turning off trading blocks all paper fills, including protective and emergency exits. Existing automation can resume when enabled.</p>
    {[
      ['trading','Trading','Master switch for manual and automated paper trades.'],
      ['ai_analysis','AI analysis','Scanner forwarding and manual or scheduled Guardian reports.'],
      ['buying','Stock buying','Long entries and purchases to close short positions.'],
      ['selling','Stock selling','Short entries and sales to close long positions.']
    ].map(([key,title,hint])=><div className="preference" key={key}>
      <div><b>{title}</b><p>{hint}</p></div>
      <button role="switch" aria-label={title} aria-checked={controls[key]} disabled={busy}
        onClick={()=>toggle(key)}>{controls[key]?'On':'Off'}</button>
    </div>)}
    <span role="status">{busy?'Saving…':message}</span>
  </section>
}

export function Profile() {
  const user=useAuth()
  return <section><h3>{user.username} / {user.role}</h3><p>{user.email}</p>
    <Form label="Change password and sign out" submit={async data=>{await api('auth/password',data); location.reload()}}>
      {field('current','Current password','password','','current-password')}
      {field('password','New password (12+ characters)','password','','new-password')}
    </Form><Logout/></section>
}

export function BrokerSettings() {
  const owner=useAuth().role==='OWNER'
  return <section><h3>Connect your Dhan account</h3><p>Verify your account before enabling Dhan reads. Only active Dhan Web tokens qualify for renewal.</p>
    {owner&&<Form label="Verify server credentials" submit={async()=>{await api('broker/environment',{}); location.reload()}}>
      <small>Use the Dhan account assigned to your username on this server.</small>
    </Form>}
    <Form label="Verify and connect" submit={async data=>{await api('broker',data); location.reload()}}>
      {field('client','Dhan client ID')}{field('token','Access token','password')}
      <label><input name="web" type="checkbox" value="true"/> This is a Dhan Web token. Renew it two hours before expiry.</label>
    </Form></section>
}

function ViewerDashboard() {
  const {data,isError,refetch}=useDesk()
  if (!data) return <p>{isError?'Dashboard unavailable':'Loading balances...'}</p>
  return <><button onClick={()=>refetch({cancelRefetch:false})}>Refresh balances</button>{Object.entries(data.balances ?? {}).map(([name,v]:[string,any])=>
    <section key={name}><h3>{name} / Paper trading</h3>
      <Metrics values={{Cash:money(v.cash),'Unrealized P&L':money(v.unrealized)}}/></section>)}</>
}

function Viewer() {
  const user=useAuth()
  const current=useLocation().pathname==='/profile'?'/profile':'/viewer'
  return <HelpProvider current={current} groups={{Viewer:{'/viewer':['Dashboard',null],'/profile':['Profile',null]}}}><div className="shell"><aside><b>Trade<span>X</span></b><nav>
    <NavLink to="/">Dashboard</NavLink><NavLink to="/profile">Profile</NavLink><HelpButton nav/></nav><Logout/></aside>
    <main><h1>View only<HelpButton/></h1><Routes>
      {/* / opens the assigned balance dashboard. /profile opens account settings. Unknown paths return home. */}
      <Route path="/" element={user.dashboard_id?<ViewerDashboard/>:<p>No dashboard assigned.</p>}/>
      <Route path="/profile" element={<Profile/>}/><Route path="*" element={<Navigate to="/" replace/>}/>
    </Routes></main></div></HelpProvider>
}

export function Users() {
  const me=useAuth()
  const {data,refetch,error}=useManual({queryKey:['users'],queryFn:()=>api('users')})
  const rows:Row[]=data?.rows ?? []
  function editor(u:Row) {
    return <Form label={u.id?'Save access':'Create user'} submit={async d=>{
      await api('users'+(u.id?'/'+u.id:''),{...d,active:d.active==='on',dashboard_id:d.role==='VIEWER'&&d.dashboard_id||null})
      await refetch()
    }}>
      {field('username','Username','text',u.username)}{field('email','Email','email',u.email)}
      {!u.id&&field('password','Initial password (12+ characters)','password','','new-password')}
      <label>Role<select name="role" defaultValue={u.role??'TRADER'}>
        <option>TRADER</option><option>VIEWER</option><option>OWNER</option></select></label>
      <label>Viewer access to paper balances<select name="dashboard_id" defaultValue={u.dashboard_id??''}>
        <option value="">No access</option>
        {rows.filter(r=>r.id!==u.id&&r.active&&r.role!=='VIEWER').map(r=><option key={r.id} value={r.id}>{r.username}</option>)}
      </select></label>
      <label><input type="checkbox" name="active" defaultChecked={u.active??true}/> Active</label>
    </Form>
  }
  return <>{error?.message}<section><h3>New user</h3>{editor({})}</section>
    {rows.map(u=><section key={JSON.stringify(u)}><details><summary>{u.username} / {u.role} / {u.active?'Active':'Inactive'}</summary>
      {u.id===me.id?'Your account':editor(u)}</details></section>)}</>
}
