import {useEffect,useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from '../services/api'

function useRead(path:string,enabled=true){
  return useQuery({queryKey:['scanner',path],queryFn:()=>api(path),enabled,retry:1})
}
export function useSearch(term:string){
  const [value,set]=useState('')
  useEffect(()=>{
    const id=setTimeout(()=>set(term.trim()),300)
    return ()=>clearTimeout(id)
  },[term])
  return useRead('stocks/search?q='+encodeURIComponent(value),value.length>0)
}
export function useCandles(id:string,symbol:string){
  return useRead('scanner/'+id+'/results/'+encodeURIComponent(symbol))
}
export function useScanner(live?:Row){
  const client=useQueryClient()
  const [chosen,choose]=useState('')
  const [message,tell]=useState('')
  const settings=useRead('scanner/strategies')
  const universes=useRead('scanner/universes')
  const profiles=useRead('scanner/profiles')
  const history=useRead('scanner/history')
  const id=chosen||live?.id||history.data?.rows[0]?.id
  const status=useQuery({
    queryKey:['scanner','status',id],queryFn:()=>api('scanner/'+id+'/status'),
    enabled:!!id,refetchInterval:q=>q.state.data?.status==='RUNNING'?1500:false
  })
  const current=live?.id===id && live && (!status.data||status.data.status==='RUNNING')?live:status.data
  const busy=current?.status==='RUNNING'||live?.status==='RUNNING'
  const results=useRead('scanner/'+id+'/results',!!id&&!!current&&current.status!=='RUNNING')
  useEffect(()=>{
    if(current && current.status!=='RUNNING'){
      client.invalidateQueries({queryKey:['scanner','scanner/history']})
      client.invalidateQueries({queryKey:['scanner','scanner/'+id+'/results']})
    }
  },[current?.status,id,client])
  const action=useMutation({
    mutationFn:({path,body}:{path:string,body:Row})=>api('scanner/'+path,body),
    onMutate:()=>tell(''),
    onSuccess:(value,{path})=>{
      if(path==='run'){
        client.setQueryData(['scanner','status',value.id],value)
        choose(value.id)
      }else if(path==='profiles')tell('Profile saved')
      else if(path==='forward-to-analysis'){
        tell(value.rows.map((r:Row)=>r.symbol+' · '+r.module2).join(' / '))
      }else tell(value.status)
      client.invalidateQueries({queryKey:['scanner']})
    },
    onError:e=>tell(e.message)
  })
  const send=(path:string,body:Row={})=>action.mutate({path,body})
  return {defaults:settings.data?.defaults,universes:universes.data?.rows,profiles:profiles.data?.profiles||{},
    error:settings.error||universes.error||status.error||results.error||profiles.error||history.error,
    history:history.data?.rows||[],current,rows:results.data?.rows||[],busy,pending:action.isPending,message,
    choose:(key:string)=>{choose(key);tell('')},refresh:()=>client.invalidateQueries({queryKey:['scanner']}),
    run:(config:Row)=>send('run',config),stop:()=>send((live?.status==='RUNNING'?live.id:id)+'/stop'),
    save:(name:string,config:Row)=>send('profiles',{name,config}),
    forward:(symbols:string[])=>send('forward-to-analysis',{id,symbols})}
}
