import {useManual} from './hooks/useManual'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from './services/api'
import {Table} from './components'

export function Preferences({path}:{path:string}){
 const client=useQueryClient()
 const schedule=path==='schedule'
 const {data,error}=useManual({queryKey:[path],queryFn:()=>api(path)})
 const profiles=useManual({queryKey:['scanner','scanner/profiles'],queryFn:()=>api('scanner/profiles'),enabled:schedule})
 const save=useMutation({mutationFn:(body:Row)=>api(path,body),onSuccess:result=>client.setQueryData([path],result)})
 if(!data)return <section>{error?.message||'Loading…'}</section>
 return <section><h3>{schedule?'Scheduled stock discovery':'Telegram alerts'}</h3>
 <p>{schedule?'For a daily scan, open Stock Scanner, set Daily scan IST and save a named profile. Clear the time and save that profile again to stop the daily scan.':'Optional outbound summaries only. Approvals always require signing in to TradeX. Leave the token blank to keep the saved credential.'}</p>
 <form key={JSON.stringify(data)} className="controls" onSubmit={e=>{
    e.preventDefault()
    const form=e.currentTarget
    const body:Row=Object.fromEntries(new FormData(form))
    body.enabled=body.enabled==='on'
    if(schedule)body.interval=Number(body.interval)
    save.mutate(body,{onSuccess:()=>{if(!schedule)form.reset()}})
 }}>
 <label><input name="enabled" disabled={schedule} defaultChecked={!schedule&&data.enabled} type="checkbox"/> Enabled</label>
 {schedule?<><label>Saved scan <select name="profile" defaultValue={data.profile} key={Object.keys(profiles.data?.profiles||{}).join()}>
 <option value="">Choose profile</option>{Object.keys(profiles.data?.profiles||{}).map(k=><option key={k}>{k}</option>)}</select></label>
 <label>First run IST <input type="time" min="08:00" max="15:30" name="start" defaultValue={data.start} required/></label>
 <select name="interval" defaultValue={data.interval}>{[0,5,15,30,60].map(i=><option key={i} value={i}>{i?'Every '+i+' min in session':'Once per weekday'}</option>)}</select></>:
 <><input type="password" name="token" autoComplete="new-password" placeholder={data.configured?'Token saved':'Bot token'}/><input name="chat" defaultValue={data.chat} placeholder="Chat ID"/></>}
 <button disabled={save.isPending}>Save</button></form>
 <p role="status">{save.error?.message||profiles.error?.message||(save.isSuccess?'Saved':'')}</p>
 {schedule&&<><p>Interval scheduling on this page is disabled. Daily scanner profiles run separately.</p>
 <h3>Saved scans</h3><Table rows={Object.entries<Row>(profiles.data?.profiles||{}).map(([name,q])=>({name,universe:q.universe,mode:q.mode,minimum:q.minScore,limit:q.limit,forward:q.forward}))}/></>}
 </section>
}